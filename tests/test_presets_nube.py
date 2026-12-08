"""Los proveedores de la nube que se ofrecen sin haberlos probado con una clave real (profile.PRESETS, 7 dic 2026):
cada uno recibe una petición que su API acepta, y un 429 respeta la espera que dice el proveedor."""
import asyncio
import unittest
from unittest import mock

import httpx

from companion import llm, profile
from companion.config import settings

SAMPLING = {"temperature": 0.8, "top_p": 0.95, "max_tokens": 200}
MSGS = [{"role": "system", "content": "s"}, {"role": "user", "content": "hola"}]


class Presets(unittest.TestCase):
    def test_direcciones(self):
        for pid, p in profile.PRESETS.items():
            if pid == "custom":
                continue
            with self.subTest(pid):
                self.assertTrue(p["base"].startswith("https://"), p["base"])
                self.assertFalse(p["base"].endswith("/"), p["base"])
                self.assertTrue(p["keys"].startswith("https://"), p["keys"])

    def test_cuerpo_de_cada_proveedor(self):
        for pid, p in profile.PRESETS.items():
            if pid == "custom":
                continue
            with self.subTest(pid), mock.patch.object(settings, "cloud_base", p["base"]), \
                    mock.patch.object(settings, "cloud_preset", pid):
                body = llm.cloud_body("modelo", MSGS, SAMPLING)
                self.assertEqual(body["model"], "modelo")
                self.assertTrue(body["stream"])
                self.assertGreater(body["max_tokens"], SAMPLING["max_tokens"])
                if pid == "anthropic":
                    # Opus 4.7+, Sonnet 5 y la API 2026-10-21 dan 400 con temperature o top_p.
                    self.assertNotIn("temperature", body)
                    self.assertNotIn("top_p", body)
                else:
                    self.assertEqual(body["temperature"], 0.8)
                    self.assertEqual(body["top_p"], 0.95)
                if pid != "gemini":
                    self.assertNotIn("reasoning_effort", body)   # solo Gemini lo entiende

    def test_429_con_retry_after(self):
        def responder(request):
            return httpx.Response(429, headers={"retry-after": "17"}, text='{"error": "rate limited"}')

        client = httpx.AsyncClient(transport=httpx.MockTransport(responder))

        async def correr():
            async for _ in llm._gemini("modelo", MSGS, SAMPLING):
                pass

        with mock.patch.object(llm, "_client", client), \
                mock.patch.object(settings, "cloud_base", profile.PRESETS["groq"]["base"]), \
                mock.patch.object(settings, "cloud_preset", "groq"):
            with self.assertRaises(llm.QuotaExceeded) as e:
                asyncio.run(correr())
        self.assertEqual(e.exception.wait, 17.0)
        self.assertFalse(e.exception.daily)


if __name__ == "__main__":
    unittest.main()
