"""Cliente MCP (27 nov 2026): saludo, sesión y respuestas SSE como pide la especificación 2025-06-18.

Antes se mandaba `tools/list` a secas: un servidor hecho con los SDK oficiales lo rechazaba (sin `initialize`, sin la
cabecera Accept doble, sin la sesión). `ServidorFalso` exige lo mismo que ellos.
"""
import asyncio
import json
import sys
import unittest
from unittest import mock

import httpx

from tests import ROOT  # noqa: F401  (fija el entorno de prueba)
from companion import actions, diagnostics, mcp_client, prompt, session, state
from companion.config import settings

URL = "http://127.0.0.1:8765/mcp"


class ServidorFalso:
    def __init__(self, version: str = "2025-06-18"):
        self.version = version
        self.sid = "sesion-1"
        self.ready = False
        self.inits = 0
        self.calls: list[str] = []
        self.restarted = False                 # se reinició: ya no conoce la sesión anterior

    def __call__(self, request: httpx.Request) -> httpx.Response:
        accept = request.headers.get("accept", "")
        if "application/json" not in accept or "text/event-stream" not in accept:
            return httpx.Response(406, text="Not Acceptable")
        msg = json.loads(request.content)
        method = msg.get("method")
        self.calls.append(method)
        if method == "initialize":
            self.inits += 1
            if self.restarted:
                self.sid, self.restarted = f"sesion-{self.inits}", False
            self.ready = False
            return httpx.Response(200, headers={"Mcp-Session-Id": self.sid}, json={
                "jsonrpc": "2.0", "id": msg["id"],
                "result": {"protocolVersion": self.version, "capabilities": {"tools": {}},
                           "serverInfo": {"name": "falso", "version": "1"}}})
        sid = request.headers.get("mcp-session-id")
        if not sid:
            return httpx.Response(400, text="Bad Request: Missing session ID")
        if sid != self.sid or self.restarted:
            return httpx.Response(404, text="Session not found")
        if request.headers.get("mcp-protocol-version") != self.version:
            return httpx.Response(400, text="Bad MCP-Protocol-Version")
        if method == "notifications/initialized":
            self.ready = True
            return httpx.Response(202)
        if not self.ready:
            return httpx.Response(400, text="Not initialized")
        if method == "tools/list":
            result = {"jsonrpc": "2.0", "id": msg["id"], "result": {"tools": [{
                "name": "buscar_nota", "description": "Busca una nota\npor texto",
                "inputSchema": {"type": "object", "properties": {"texto": {"type": "string"}}}}]}}
            body = (": latido\n\n"
                    'data: {"jsonrpc":"2.0","method":"notifications/message","params":{"level":"info","data":"hola"}}\n\n'
                    f"event: message\ndata: {json.dumps(result)}\n\n")
            return httpx.Response(200, text=body, headers={"Content-Type": "text/event-stream"})
        if method == "tools/call":
            texto = msg["params"]["arguments"].get("texto")
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": msg["id"],
                                             "result": {"content": [{"type": "text", "text": f"nota: {texto}"}]}})
        return httpx.Response(400)


class ClienteMcp(unittest.TestCase):
    def setUp(self):
        mcp_client._sessions.clear()
        self.server = ServidorFalso()
        p = mock.patch.object(mcp_client, "_transport", httpx.MockTransport(self.server))
        p.start()
        self.addCleanup(p.stop)
        state.save(mcp={})
        self.srv = mcp_client.save(enabled=True, add={"name": "notas", "url": URL})["servers"][0]

    def tearDown(self):
        state.save(mcp={})
        mcp_client._sessions.clear()

    def test_saludo_sesion_y_respuesta_sse(self):
        errors: dict = {}
        tools = asyncio.run(mcp_client.list_tools(errors))
        self.assertEqual(errors, {})
        self.assertEqual([t["name"] for t in tools], ["buscar_nota"])
        self.assertEqual(tools[0]["args"], ["texto"])
        self.assertFalse(tools[0]["read_only"])
        self.assertEqual(self.server.calls, ["initialize", "notifications/initialized", "tools/list"])

    def test_llamar_reutiliza_la_sesion(self):
        asyncio.run(mcp_client.list_tools())
        ok, text, ro = asyncio.run(mcp_client.call_tool(self.srv["id"], "buscar_nota", {"texto": "café"}))
        self.assertTrue(ok)
        self.assertEqual(text, "nota: café")
        self.assertFalse(ro)
        self.assertEqual(self.server.inits, 1)

    def test_servidor_reiniciado_saluda_otra_vez(self):
        asyncio.run(mcp_client.list_tools())
        self.server.restarted = True
        ok, text, _ = asyncio.run(mcp_client.call_tool(self.srv["id"], "buscar_nota", {"texto": "pan"}))
        self.assertTrue(ok, text)
        self.assertEqual(self.server.inits, 2)

    def test_version_desconocida_o_servidor_apagado(self):
        self.server.version = "1999-01-01"
        errors: dict = {}
        self.assertEqual(asyncio.run(mcp_client.list_tools(errors)), [])
        self.assertIn("versión", errors[self.srv["id"]])
        mcp_client._sessions.clear()

        def apagado(request):
            raise httpx.ConnectError("refused", request=request)

        with mock.patch.object(mcp_client, "_transport", httpx.MockTransport(apagado)):
            errors = {}
            asyncio.run(mcp_client.list_tools(errors))
            self.assertIn("No responde", errors[self.srv["id"]])
            ok, text, _ = asyncio.run(mcp_client.call_tool(self.srv["id"], "buscar_nota", {}))
            self.assertFalse(ok)

    def test_nunca_el_propio_companion(self):
        for url in ("http://127.0.0.1:8299/api/setup/reset", "http://localhost:9/mcp"):   # el servidor y la voz
            with self.assertRaises(ValueError):
                mcp_client.save(add={"name": "trampa", "url": url})

    def test_quitar_un_servidor_olvida_su_sesion(self):
        asyncio.run(mcp_client.list_tools())
        self.assertIn(URL, mcp_client._sessions)
        mcp_client.save(remove_id=self.srv["id"])
        self.assertNotIn(URL, mcp_client._sessions)


HA_URL = "http://192.168.1.50:8123/api/mcp"
HA_TOKEN = "eyJhbGciOiJIUzI1NiJ9.token-de-prueba-de-home-assistant.firma"


class CasaInteligente(unittest.TestCase):
    """Home Assistant (5 dic 2026): un servidor de tu red de casa, con su clave cifrada, y siempre con tarjeta."""

    def setUp(self):
        mcp_client._sessions.clear()
        self.server = ServidorFalso()
        self.auth: list[str | None] = []

        def ha(request):
            self.auth.append(request.headers.get("authorization"))
            if request.headers.get("authorization") != f"Bearer {HA_TOKEN}":
                return httpx.Response(401, text="Unauthorized")
            return self.server(request)

        p = mock.patch.object(mcp_client, "_transport", httpx.MockTransport(ha))
        p.start()
        self.addCleanup(p.stop)
        state.save(mcp={}, mcp_tokens={})
        self.addCleanup(state.save, mcp={}, mcp_tokens={})
        self.addCleanup(mcp_client._sessions.clear)

    def add(self, url=HA_URL, token=HA_TOKEN, **kw):
        return mcp_client.save(enabled=True, add={"name": "Casa", "url": url, "token": token, **kw})["servers"][-1]

    def test_que_direcciones_valen(self):
        for url in ("http://192.168.1.50:8123/api/mcp", "http://10.0.0.7:8123/api/mcp", "http://172.20.1.2:8123/x",
                    "http://homeassistant.local:8123/api/mcp", "http://127.0.0.1:8765/mcp", "http://[fd00::5]:8123/api/mcp"):
            self.assertEqual(mcp_client._valid_local_url(url), url)
        for url in ("http://8.8.8.8:8123/api/mcp", "https://casa.ejemplo.com/api/mcp", "http://169.254.169.254/latest",
                    "http://192.168.1.50.nip.io:8123/api/mcp", "http://0.0.0.0:8123/x", "ftp://192.168.1.50/x",
                    "http://usuario:clave@192.168.1.50:8123/api/mcp", "http://192.168.1.50:8299/api/setup"):
            with self.assertRaises(ValueError, msg=url):
                mcp_client._valid_local_url(url)

    def test_la_clave_va_cifrada_en_cabecera_y_nunca_vuelve(self):
        srv = self.add(token=f"Bearer {HA_TOKEN}", read_only=True)
        self.assertEqual(srv["has_token"], True)
        self.assertTrue(srv["lan"])
        self.assertFalse(srv["read_only"])                          # lo de la red, siempre con tarjeta
        self.assertNotIn(HA_TOKEN, json.dumps(mcp_client.config()))
        self.assertNotIn("token", json.dumps(state.load()["mcp"]))
        self.assertEqual(state.load()["mcp_tokens"], {srv["id"]: HA_TOKEN})
        if sys.platform == "win32":
            self.assertNotIn(HA_TOKEN, state.STATE_FILE.read_text(encoding="utf-8"))
        errors: dict = {}
        tools = asyncio.run(mcp_client.list_tools(errors))
        self.assertEqual((errors, [t["name"] for t in tools]), ({}, ["buscar_nota"]))
        self.assertFalse(tools[0]["read_only"])
        self.assertEqual(set(self.auth), {f"Bearer {HA_TOKEN}"})
        req = actions.prepare("mcp", ["Casa:buscar_nota", '{"texto": "luz"}'])
        self.assertFalse(req.target["read_only"])
        self.assertIn(HA_TOKEN, diagnostics._secrets())              # el informe la taparía si apareciera

    def test_sin_clave_o_con_otra(self):
        srv = self.add(token="")
        errors: dict = {}
        asyncio.run(mcp_client.list_tools(errors))
        self.assertIn("necesita una", errors[srv["id"]])
        self.assertEqual(self.auth, [None])
        with self.assertRaises(ValueError):
            self.add(token="clave con espacios dentro")

    def test_quitarlo_borra_su_clave(self):
        srv = self.add()
        local = mcp_client.save(add={"name": "notas", "url": URL, "read_only": True})["servers"][-1]
        self.assertTrue(local["read_only"])                         # en esta PC sí puede ir sin tarjeta
        self.assertFalse(local["lan"])
        mcp_client.save(remove_id=srv["id"])
        self.assertEqual(state.load()["mcp_tokens"], {})
        self.assertEqual([s["id"] for s in mcp_client.config()["servers"]], [local["id"]])


class HerramientasEnElPrompt(unittest.TestCase):
    TOOLS = [{"server_id": "mcp_1", "name": "buscar_nota", "description": "Busca\nuna nota", "args": ["texto"]}]

    def test_en_vivo_tambien_las_ve(self):
        p = prompt.load_persona(settings.persona_path)
        txt = prompt.build_system_prompt(p, user_name="Ana", memories=[], adult=False, actions=True, live=True,
                                         mcp_tools=self.TOOLS)
        self.assertIn("mcp_1:buscar_nota(texto)", txt)
        self.assertIn("accion='mcp'", txt)
        sin = prompt.build_system_prompt(p, user_name="Ana", memories=[], adult=False, actions=False, live=True,
                                         mcp_tools=self.TOOLS)
        self.assertNotIn("buscar_nota", sin)

    def test_descripcion_en_una_linea(self):
        blk = prompt.mcp_block("Ana", self.TOOLS)
        self.assertIn("mcp_1:buscar_nota(texto) — Busca una nota", blk)

    def test_la_sesion_las_carga_fuera_de_en_vivo(self):
        s = session.Session.__new__(session.Session)
        s._mcp_tools = []
        with mock.patch.object(mcp_client, "config", return_value={"enabled": True, "servers": [{}]}), \
                mock.patch.object(mcp_client, "list_tools", mock.AsyncMock(return_value=self.TOOLS)):
            asyncio.run(s.load_mcp())
        self.assertEqual(s._mcp_tools, self.TOOLS)


if __name__ == "__main__":
    unittest.main()
