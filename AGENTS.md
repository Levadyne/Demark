# DEMARK (by LEVADYNE) — AI-Assisted Engineering Rules & Prompt Architecture (`AGENTS.md`)

Bu dosya, DEMARK projesinin geliştirilmesinde kullanılan yapay zekâ mühendislik kurallarını, bağlam yönetimi stratejisini, model seçim gerekçelerini ve üretim içi sistem prompt / GBNF kısıtlama mimarisini belgeler.

---

## 1. Mimari İlkeler (Coding Agent Kuralları)
1. **Tek Kanallı Doğrulanabilir Güvenlik:** Gizlilik/KVKK sisteminde düşük doğruluklu "hızlı mod" kabul edilmez. Tüm belgeler deterministik + anlamsal + doğrulama kapısından geçer.
2. **Çekirdek-Arayüz İzolasyonu:** `levadyne_core/` paketi `apps/desktop`, `apps/cli` ve `apps/api` katmanlarından %100 bağımsızdır; tüm veri akışı katı **Pydantic v2** sözleşmeleriyle (`schemas/`) yönetilir.
3. **Fail-Closed & Fail-Safe Tasarım:**
   - Aynı ön ada sahip 2+ kişi çakışmasında (`entity_graph.py`) sistem tahmin yürütmez, insan inceleme kuyruğuna yönlendirir.
   - Maskeleme sonrası doğrulama kapısı (`verifier.py`) deterministik sızıntı bulursa sertifikayı başarısız işaretler.
4. **Sıfır Harici Ağ Bağımlılığı:** Ön yüz fontları (WOFF2) ve SVG varlıkları çevrimdışı gömülüdür; `llama-server` yalnızca `127.0.0.1` loopback arayüzünde dinler.
5. **Tek Tasarım Token Kaynağı:** Tüm arayüz bileşenleri `apps/desktop/frontend/styles/variables.css` üzerinden tek monokrom (`#09090B` / `#FFFFFF`) sistemle yönetilir.

---

## 2. Çoklu Model Stratejisi (Neden Tek Model Değil?)
| Görev | Kullanılan Katman / Model | Gerekçe |
| :--- | :--- | :--- |
| Yapısal PII (TCKN, IBAN, Tel, Tarih, Protokol) | Deterministik Regex + Mod-10/11 | Olasılıksal modeller %100 recall garanti edemez; kural motoru garantiler. |
| Hızlı Semantik Aday Üretimi | `BERTurk ONNX Int8` (yerel CPU) | Milisaniyeler içinde kişi/kurum/konum aday havuzu çıkarır. |
| Bağlam, Eşsesli, Eş-Gönderim & Dolaylı Risk | `Qwen3-4B-Q4_K_M` (`llama-server` Vulkan IPC) | Apache 2.0 lisanslı, tüketici donanımında yerel çalışır, Türkçe bağlam başarısı yüksek. |
| Alan Bağlamı Koruması (APA, ICD-10, Kanun) | Deterministik Politika Kalkanı (YAML) | LLM halüsinasyon yapsa bile korunan alan terimlerini koşulsuz veto eder. |

---

## 3. Bağlam, Token ve Halüsinasyon Yönetimi
- **Kayan Pencere + Varlık Belleği (`adjudicator.py`):** Uzun belgeler `2400` karakterlik pencerelere bölünür; önceki pencerelerde teyit edilen varlıklar (`entity_memory`) sonraki pencerelere özet olarak taşınır.
- **KV Prompt Önbelleği (`cache_prompt: true`):** Sistem promptu tekrar eden pencerelerde ve ardışık belgelerde yeniden hesaplanmaz.
- **GBNF Katı JSON Kısıtlaması (`grammar.py`):** Token örnekleme seviyesinde `COMPACT_ADJUDICATION_SCHEMA` zorlanır → %0 JSON bozulması, ~3x daha az çıktı tokenı.
- **Ofset Doğrulaması (`span_aligner.py`):** LLM'in ürettiği her ifade belge metninde gerçek karakter aralığına eşlenir; metinde karşılığı olmayan halüsinatif çıktılar otomatik elenir.
- **Sektörel Sistem Promptları:** `levadyne_core/reasoning/adjudicator.py` içindeki `BASE_SYSTEM_PROMPT` ve `DOMAIN_PROTECTION_PROMPTS` (academic, legal, healthcare, corporate).
