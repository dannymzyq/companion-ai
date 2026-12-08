use crate::play::plain;
use chrono::{Local, TimeZone};
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

pub fn is_private_fact(text: &str) -> bool {
    static PRIV_RE: OnceLock<Regex> = OnceLock::new();
    let re = PRIV_RE.get_or_init(|| {
        Regex::new(
            r"(?i)(\b(contrase[nñ]a|password|passwd|clave\s+secreta|api[\s_-]?key|token|seed\s*phrase|cvv|pin\s+bancario|iban)\b|\b(sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{25,}|gsk_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,})\b|\b(?:\d[ -]*?){13,19}\b)",
        )
        .unwrap()
    });
    re.is_match(text)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StoredMessage {
    #[serde(default)]
    pub id: u64,
    pub role: String,
    pub text: String,
    pub emotion: Option<String>,
    pub ts: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StoredMemory {
    #[serde(default)]
    pub id: u64,
    pub fact: String,
    pub ts: f64,
    #[serde(default)]
    pub pinned: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StoredSummary {
    pub text: String,
    pub ts: f64,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
struct StoreData {
    #[serde(default)]
    next_id: u64,
    #[serde(default)]
    next_msg: u64,
    messages: Vec<StoredMessage>,
    memories: Vec<StoredMemory>,
    summaries: Vec<StoredSummary>,
}

pub struct MemoryStore {
    file: PathBuf,
    backups: PathBuf,
    data: Mutex<StoreData>,
    last_backup: Mutex<f64>,
}

/// Historial (Ajustes › Memoria), como store.history de la PC: de 50 en 50, del más nuevo al más viejo.
pub const HISTORY_PAGE: usize = 50;
/// Copias de seguridad diarias de los recuerdos (como store.backup de la PC, 28 nov 2026; aquí desde el 7 dic):
/// una cada 20 horas en data/copias, y se guardan las 7 más nuevas.
const BACKUP_KEEP: usize = 7;
const BACKUP_EVERY: f64 = 20.0 * 3600.0;

/// Un mensaje como se lee en el historial: sin las etiquetas que se guardan con la respuesta ([emo: …], [gesto: …]).
pub fn plain_message(text: &str) -> String {
    static TAG: OnceLock<Regex> = OnceLock::new();
    let re = TAG.get_or_init(|| Regex::new(r"\[\s*[\p{L}][\p{L}_]*\s*:[^\]]*\]\s*").unwrap());
    re.replace_all(text, " ").split_whitespace().collect::<Vec<_>>().join(" ")
}

/// Las palabras de una búsqueda: sin signos, sin tildes y de dos letras o más (como search_terms de la PC).
pub fn search_terms(query: &str) -> Vec<String> {
    query
        .split_whitespace()
        .map(|w| plain(w).chars().filter(|c| c.is_alphanumeric() || *c == '_').collect::<String>())
        .filter(|w| w.chars().count() >= 2)
        .take(8)
        .collect()
}

fn history_row(m: &StoredMessage) -> Value {
    json!({"id": m.id, "role": m.role, "text": plain_message(&m.text), "ts": m.ts})
}

fn now_secs() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

impl MemoryStore {
    pub fn new(data_dir: &Path) -> Self {
        let file = data_dir.join("live_memory.json");
        let mut data = fs::read_to_string(&file)
            .ok()
            .and_then(|s| serde_json::from_str::<StoreData>(&s).ok())
            .unwrap_or_default();
        let mut max_id = data.next_id;
        for m in &mut data.memories {
            if m.id == 0 {
                max_id += 1;
                m.id = max_id;
            } else if m.id > max_id {
                max_id = m.id;
            }
        }
        data.next_id = max_id;
        let mut max_msg = data.next_msg;
        for m in &data.messages {
            max_msg = max_msg.max(m.id);
        }
        for m in &mut data.messages {
            if m.id == 0 {
                max_msg += 1;
                m.id = max_msg;
            }
        }
        data.next_msg = max_msg;
        let store = Self {
            file,
            backups: data_dir.join("copias"),
            data: Mutex::new(data),
            last_backup: Mutex::new(f64::NEG_INFINITY),
        };
        store.backup(now_secs(), false);
        store
    }

    fn backup_files(&self) -> Vec<PathBuf> {
        let mut out: Vec<PathBuf> = fs::read_dir(&self.backups)
            .map(|rd| {
                rd.filter_map(|e| e.ok().map(|e| e.path()))
                    .filter(|p| {
                        p.file_name()
                            .and_then(|n| n.to_str())
                            .map(|n| n.starts_with("live_memory-") && n.ends_with(".json"))
                            .unwrap_or(false)
                    })
                    .collect()
            })
            .unwrap_or_default();
        out.sort();
        out
    }

    /// Copia live_memory.json en data/copias si la última tiene más de 20 horas (o con `force`), y deja las 7 más
    /// nuevas. Devuelve la ruta de la copia nueva, o None si no tocaba (o no hay nada que copiar).
    pub fn backup(&self, now: f64, force: bool) -> Option<PathBuf> {
        let mut last = self.last_backup.lock().unwrap();
        if !force && now - *last < BACKUP_EVERY {
            return None;
        }
        if !self.file.is_file() {
            return None;
        }
        let copies = self.backup_files();
        if !force {
            if let Some(newest) = copies.last() {
                let stamp = newest
                    .file_stem()
                    .and_then(|n| n.to_str())
                    .and_then(|n| n.strip_prefix("live_memory-"))
                    .and_then(|n| chrono::NaiveDateTime::parse_from_str(n, "%Y%m%d-%H%M%S").ok())
                    .and_then(|t| t.and_local_timezone(Local).single())
                    .map(|t| t.timestamp() as f64);
                if let Some(t) = stamp {
                    if now - t < BACKUP_EVERY {
                        *last = t;
                        return None;
                    }
                }
            }
        }
        fs::create_dir_all(&self.backups).ok()?;
        let name = Local
            .timestamp_opt(now as i64, 0)
            .single()?
            .format("live_memory-%Y%m%d-%H%M%S.json")
            .to_string();
        let dest = self.backups.join(name);
        let tmp = dest.with_extension("tmp");
        fs::copy(&self.file, &tmp).ok()?;
        fs::rename(&tmp, &dest).ok()?;      // a medias no queda nunca una copia con el nombre bueno
        *last = now;
        let copies = self.backup_files();
        if copies.len() > BACKUP_KEEP {
            for old in &copies[..copies.len() - BACKUP_KEEP] {
                let _ = fs::remove_file(old);
            }
        }
        Some(dest)
    }

    pub fn history(&self, query: &str, before: u64, limit: usize) -> Value {
        let q = query.trim();
        let terms = search_terms(q);
        let cap = if before > 0 { before } else { u64::MAX };
        let d = self.data.lock().unwrap();
        let mut rows: Vec<&StoredMessage> = Vec::new();
        for m in d.messages.iter().rev() {
            if rows.len() > limit {
                break;
            }
            if m.id >= cap {
                continue;
            }
            if !terms.is_empty() {
                let words: Vec<String> = plain(&plain_message(&m.text))
                    .split(|c: char| !(c.is_alphanumeric() || c == '_'))
                    .map(|w| w.to_string())
                    .collect();
                // por el principio de la palabra y sin mirar tildes
                if !terms.iter().all(|t| words.iter().any(|w| w.starts_with(t.as_str()))) {
                    continue;
                }
            }
            rows.push(m);
        }
        let more = rows.len() > limit;
        let items: Vec<Value> = rows.iter().take(limit).map(|m| history_row(m)).collect();
        json!({"items": items, "more": more, "query": q, "terms": terms})
    }

    pub fn history_around(&self, id: u64, span: usize) -> Value {
        let d = self.data.lock().unwrap();
        let Some(i) = d.messages.iter().position(|m| m.id == id) else {
            return json!({"items": [], "focus": id});
        };
        let start = i.saturating_sub(span);
        let end = (i + span + 1).min(d.messages.len());
        let items: Vec<Value> = d.messages[start..end].iter().map(history_row).collect();
        json!({"items": items, "focus": id})
    }

    fn save(&self, data: &StoreData) {
        let tmp = self.file.with_extension("tmp");
        if let Ok(s) = serde_json::to_string_pretty(data) {
            if fs::write(&tmp, s).is_ok() {
                let _ = fs::rename(&tmp, &self.file);
            }
        }
    }

    pub fn add_message(&self, role: &str, text: &str, emotion: Option<&str>) {
        let text = text.trim();
        if text.is_empty() {
            return;
        }
        let mut d = self.data.lock().unwrap();
        d.next_msg += 1;
        let id = d.next_msg;
        d.messages.push(StoredMessage {
            id,
            role: role.to_string(),
            text: text.to_string(),
            emotion: emotion.map(|e| e.to_string()),
            ts: now_secs(),
        });
        if d.messages.len() > 400 {
            let drain = d.messages.len() - 400;
            d.messages.drain(0..drain);
        }
        self.save(&d);
        drop(d);
        self.backup(now_secs(), false);      // Companion Live puede quedarse abierto días: la copia del día también
    }

    pub fn recent_messages(&self, limit: usize) -> Vec<StoredMessage> {
        let d = self.data.lock().unwrap();
        let start = d.messages.len().saturating_sub(limit);
        d.messages[start..].to_vec()
    }

    pub fn previous_ts(&self) -> Option<f64> {
        let d = self.data.lock().unwrap();
        d.messages.last().map(|m| m.ts)
    }

    pub fn add_memory(&self, fact: &str) -> bool {
        let fact = fact.trim().trim_end_matches('.').trim();
        if fact.is_empty() || is_private_fact(fact) {
            return false;
        }
        let low = fact.to_lowercase();
        let mut d = self.data.lock().unwrap();
        if d.memories
            .iter()
            .any(|m| m.fact.trim_end_matches('.').to_lowercase() == low)
        {
            return false;
        }
        d.next_id += 1;
        let id = d.next_id;
        d.memories.push(StoredMemory {
            id,
            fact: fact.to_string(),
            ts: now_secs(),
            pinned: false,
        });
        if d.memories.len() > 200 {
            // Preserve pinned memories when trimming oldest
            if let Some(pos) = d.memories.iter().position(|m| !m.pinned) {
                d.memories.remove(pos);
            }
        }
        self.save(&d);
        true
    }

    pub fn update_memory(&self, id: u64, content: Option<&str>, pinned: Option<bool>) -> bool {
        let mut d = self.data.lock().unwrap();
        let Some(item) = d.memories.iter_mut().find(|m| m.id == id) else {
            return false;
        };
        if let Some(c) = content {
            let clean = c.trim().trim_end_matches('.').trim();
            if clean.is_empty() || is_private_fact(clean) {
                return false;
            }
            item.fact = clean.to_string();
        }
        if let Some(p) = pinned {
            item.pinned = p;
        }
        self.save(&d);
        true
    }

    pub fn memories(&self, limit: usize) -> Vec<String> {
        let d = self.data.lock().unwrap();
        let mut pinned: Vec<String> = d.memories.iter().filter(|m| m.pinned).map(|m| m.fact.clone()).collect();
        let rest_cap = limit.saturating_sub(pinned.len());
        let unpinned: Vec<&StoredMemory> = d.memories.iter().filter(|m| !m.pinned).collect();
        let start = unpinned.len().saturating_sub(rest_cap);
        pinned.extend(unpinned[start..].iter().map(|m| m.fact.clone()));
        pinned
    }

    pub fn delete_memory(&self, fact: &str) {
        let mut d = self.data.lock().unwrap();
        d.memories.retain(|m| m.fact != fact);
        self.save(&d);
    }

    pub fn public_memory(&self) -> Value {
        let d = self.data.lock().unwrap();
        let facts: Vec<String> = d.memories.iter().map(|m| m.fact.clone()).collect();
        let summaries = Self::format_summaries(&d.summaries);
        json!({ "facts": facts, "summaries": summaries, "can_undo": false })
    }

    pub fn diary(&self, query: &str) -> Value {
        let q = plain(query);
        let d = self.data.lock().unwrap();
        let mut items: Vec<Value> = d
            .memories
            .iter()
            .filter(|m| q.is_empty() || plain(&m.fact).contains(&q))
            .map(|m| {
                json!({
                    "id": m.id,
                    "content": m.fact,
                    "pinned": m.pinned,
                    "ts": m.ts,
                })
            })
            .collect();
        items.sort_by(|a, b| {
            let pa = a.get("pinned").and_then(|v| v.as_bool()).unwrap_or(false);
            let pb = b.get("pinned").and_then(|v| v.as_bool()).unwrap_or(false);
            pb.cmp(&pa)
        });
        let diary: Vec<Value> = Self::format_summaries(&d.summaries)
            .into_iter()
            .filter(|s| {
                q.is_empty()
                    || s.get("text")
                        .and_then(|v| v.as_str())
                        .map(|t| plain(t).contains(&q))
                        .unwrap_or(false)
            })
            .collect();
        json!({ "items": items, "diary": diary, "can_undo": false })
    }

    /// Recuerdos con `fact`, como la PC (hasta la 0.11.1 aquí era `content`, que la PC no leía).
    pub fn export_memories(&self) -> (Vec<Value>, Vec<Value>) {
        let d = self.data.lock().unwrap();
        let mems = d
            .memories
            .iter()
            .filter(|m| !is_private_fact(&m.fact))
            .map(|m| json!({"fact": m.fact, "pinned": m.pinned, "ts": m.ts}))
            .collect();
        let sums = d
            .summaries
            .iter()
            .map(|s| json!({"text": s.text, "ts": s.ts}))
            .collect();
        (mems, sums)
    }

    /// Añade los recuerdos de una mochila que no estén ya. Nunca borra: hasta la 0.11.1, un `merge: false` en el
    /// archivo vaciaba los recuerdos.
    pub fn import_memories(&self, memories: &[Value]) -> usize {
        let mut d = self.data.lock().unwrap();
        let mut added = 0usize;
        for m in memories {
            let content = m
                .get("content")
                .or_else(|| m.get("fact"))
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim()
                .trim_end_matches('.')
                .trim();
            if content.is_empty() || is_private_fact(content) {
                continue;
            }
            let pinned = m.get("pinned").and_then(|v| v.as_bool()).unwrap_or(false);
            let low = content.to_lowercase();
            if let Some(existing) = d
                .memories
                .iter_mut()
                .find(|x| x.fact.trim_end_matches('.').to_lowercase() == low)
            {
                if pinned {
                    existing.pinned = true;
                }
                continue;
            }
            d.next_id += 1;
            let next_id = d.next_id;
            d.memories.push(StoredMemory {
                id: next_id,
                fact: content.to_string(),
                ts: m.get("ts").and_then(|v| v.as_f64()).unwrap_or_else(now_secs),
                pinned,
            });
            added += 1;
        }
        self.save(&d);
        added
    }

    /// Añade los resúmenes de una mochila que no estén ya (mismo texto).
    pub fn import_summaries(&self, summaries: &[Value]) -> usize {
        let mut d = self.data.lock().unwrap();
        let mut added = 0usize;
        for s in summaries.iter().take(200) {
            let text: String = s
                .get("text")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim()
                .chars()
                .take(900)
                .collect();
            if text.chars().count() <= 20
                || is_private_fact(&text)
                || d.summaries.iter().any(|x| x.text.trim() == text)
            {
                continue;
            }
            let ts = s.get("ts").and_then(|v| v.as_f64()).filter(|t| *t > 0.0).unwrap_or_else(now_secs);
            d.summaries.push(StoredSummary { text, ts });
            added += 1;
        }
        if added > 0 {
            self.save(&d);
        }
        added
    }

    fn format_summaries(summaries: &[StoredSummary]) -> Vec<Value> {
        summaries
            .iter()
            .rev()
            .take(50)
            .rev()
            .map(|s| {
                let dt = Local
                    .timestamp_opt(s.ts as i64, 0)
                    .single()
                    .map(|t| t.format("%d/%m/%Y").to_string())
                    .unwrap_or_default();
                json!({"text": s.text, "date": dt})
            })
            .collect()
    }

    /// Borra el historial y los recuerdos, y también sus copias: «Olvidar todo» no se puede deshacer (como la PC).
    pub fn forget_all(&self) {
        let mut d = self.data.lock().unwrap();
        let next_msg = d.next_msg;
        *d = StoreData { next_msg, ..StoreData::default() };
        let _ = fs::remove_file(&self.file);
        for f in self.backup_files() {
            let _ = fs::remove_file(f);
        }
        *self.last_backup.lock().unwrap() = f64::NEG_INFINITY;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn filters_private_facts_and_pins() {
        let tmp = std::env::temp_dir().join(format!("companion_rust_store_{}", uuid::Uuid::new_v4()));
        let _ = fs::create_dir_all(&tmp);
        let store = MemoryStore::new(&tmp);
        assert!(!store.add_memory("Mi contraseña del banco es Secreta123"));
        assert!(!store.add_memory("Mi clave es sk-1234567890abcdefghijklmnop"));
        assert!(store.add_memory("Tiene un gato llamado Mochi"));
        let d = store.diary("");
        let id = d["items"][0]["id"].as_u64().unwrap();
        assert!(store.update_memory(id, None, Some(true)));
        assert_eq!(store.diary("")["items"][0]["pinned"], json!(true));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn backpack_import_adds_without_wiping_and_reads_every_edition() {
        let tmp = std::env::temp_dir().join(format!("companion_rust_store_{}", uuid::Uuid::new_v4()));
        let _ = fs::create_dir_all(&tmp);
        let store = MemoryStore::new(&tmp);
        assert!(store.add_memory("Colecciona discos de vinilo"));
        // `fact` (la PC) y `content` (el teléfono y Companion Live hasta la 0.11.1)
        let mems = vec![
            json!({"fact": "Le encanta el café de Colombia", "pinned": true}),
            json!({"content": "Entrena para una maratón en marzo"}),
            json!({"fact": "Colecciona discos de vinilo"}),
        ];
        assert_eq!(store.import_memories(&mems), 2);
        assert_eq!(store.import_memories(&mems), 0);
        let (exported, _) = store.export_memories();
        assert_eq!(exported.len(), 3);
        assert!(exported.iter().all(|m| m.get("fact").and_then(|v| v.as_str()).is_some()));
        let sums = vec![json!({"text": "Hablaron de un viaje largo a la costa en verano", "ts": 2.0})];
        assert_eq!(store.import_summaries(&sums), 1);
        assert_eq!(store.import_summaries(&sums), 0);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn history_pages_searches_without_accents_and_strips_tags() {
        let tmp = std::env::temp_dir().join(format!("companion_rust_store_{}", uuid::Uuid::new_v4()));
        let _ = fs::create_dir_all(&tmp);
        let store = MemoryStore::new(&tmp);
        store.add_message("user", "Mañana tengo examen de matemáticas", None);
        store.add_message("assistant", "[emo: alegre] ¡Suerte con el examen! [gesto: pulgar]", Some("alegre"));
        for i in 0..60 {
            store.add_message("user", &format!("mensaje de relleno {i}"), None);
        }
        let p1 = store.history("", 0, HISTORY_PAGE);
        assert_eq!(p1["items"].as_array().unwrap().len(), HISTORY_PAGE);
        assert_eq!(p1["more"], json!(true));
        assert_eq!(p1["items"][0]["text"], json!("mensaje de relleno 59"));
        let last = p1["items"][HISTORY_PAGE - 1]["id"].as_u64().unwrap();
        let p2 = store.history("", last, HISTORY_PAGE);
        assert_eq!(p2["more"], json!(false));
        let r = store.history("MATEMAT exa", 0, HISTORY_PAGE);
        assert_eq!(r["items"].as_array().unwrap().len(), 1);
        assert_eq!(r["terms"], json!(["matemat", "exa"]));
        let e = store.history("suerte", 0, HISTORY_PAGE);
        assert_eq!(e["items"][0]["text"], json!("¡Suerte con el examen!"));
        let id = e["items"][0]["id"].as_u64().unwrap();
        let ctx = store.history_around(id, 1);
        assert_eq!(ctx["items"].as_array().unwrap().len(), 3);
        assert_eq!(ctx["items"][1]["id"].as_u64(), Some(id));
        // los ids siguen tras reabrir (y los mensajes guardados antes, sin id, reciben uno)
        drop(store);
        let again = MemoryStore::new(&tmp);
        again.add_message("user", "uno más", None);
        let top = again.history("", 0, 1);
        assert!(top["items"][0]["id"].as_u64().unwrap() > id);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn daily_backups_keep_a_week_and_forget_all_removes_them() {
        let tmp = std::env::temp_dir().join(format!("companion_rust_store_{}", uuid::Uuid::new_v4()));
        let _ = fs::create_dir_all(&tmp);
        let store = MemoryStore::new(&tmp);
        assert!(store.backup(1_000_000.0, false).is_none(), "sin archivo todavía no hay nada que copiar");
        store.add_memory("Tiene un gato llamado Mochi");
        let base = 1_800_000_000.0;
        assert!(store.backup(base, true).is_some());
        assert!(store.backup(base + 3600.0, false).is_none(), "menos de 20 horas: no toca");
        for day in 1..10 {
            assert!(store.backup(base + day as f64 * 86_400.0, false).is_some(), "día {day}");
        }
        assert_eq!(store.backup_files().len(), BACKUP_KEEP);
        let copy = fs::read_to_string(store.backup_files().last().unwrap()).unwrap();
        assert!(copy.contains("Mochi"));
        store.forget_all();
        assert!(store.backup_files().is_empty());
        let _ = fs::remove_dir_all(&tmp);
    }
}
