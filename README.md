# DEMARK (by LEVADYNE)

> **Not:** Boyut sınırı nedeniyle bu arşivde yalnızca kaynak kod ve metin/yapılandırma dosyaları yer almaktadır. Yerel yapay zekâ model ağırlıkları (`models/tr_ner_onnx`, `models/Qwen3-4B-Q4_K_M.gguf`, `models/llama_bin`) boyutu (~2.7 GB) nedeniyle harici olarak indirilir · **Kaynak kod deposu:** https://github.com/Levadyne/Demark · **Canlı Web Sitesi:** https://levadyne.github.io/Demark/

---

## 1. Proje Özeti
**DEMARK**, veri mahremiyetinin kritik olduğu sektörlerde (hukuk, sağlık, akademik nitel araştırma, kurumsal KVKK) hassas Türkçe/çok dilli belgeleri (`.docx`, `.pdf`, `.txt`) bulut API'lerine göndermeden **%100 cihaz içinde (on-device / air-gapped)** anonimleştiren ve maskeleme sonrası sıfır sızıntıyı kriptografik olarak doğrulayan bir gizlilik platformudur.

- **Canlı Web Sitesi & Tarayıcı Demosu:** https://levadyne.github.io/Demark/
- **Tek Tıkla Windows Uygulaması İndir (`DEMARK.exe`):** https://github.com/Levadyne/Demark/releases/latest/download/DEMARK-Windows.zip
- **Kaynak Kod Deposu:** https://github.com/Levadyne/Demark

## 2. Teknoloji Yığını
- **Dil:** Python 3.11+ (çekirdek motor, CLI, REST API, masaüstü köprüsü), Vanilla ES6 JavaScript / HTML5 / CSS3 (sıfır-CDN gömülü masaüstü ön yüzü)
- **Belge İşleme:** `PyMuPDF` (`pymupdf` — PDF metin/tablo/sayfa çıkarımı ve fiziksel koordinat redaksiyonu), `python-docx` (yerinde XML koruyan DOCX yaması)
- **Doğrulama ve Şemalar:** `Pydantic v2`, `PyYAML`, `cryptography` (AES-256-GCM + PBKDF2-HMAC-SHA256)
- **Yerel Yapay Zekâ Motoru:** `onnxruntime` + `tokenizers` (BERTurk ONNX Int8 CPU kodlayıcı), resmi `llama.cpp` Vulkan `llama-server` loopback (`127.0.0.1`) IPC + `Qwen3-4B-Q4_K_M.gguf` (Apache 2.0) + GBNF katı JSON şeması
- **Uygulama Yüzeyleri:** `pywebview` (masaüstü uygulaması), `argparse` (toplu CLI), `FastAPI` + `uvicorn` (yerel REST API / AI Privacy Proxy)
- **Veri Deposu:** Yerel JSON deposu (`~/.levadyne/users.json` — PBKDF2-HMAC-SHA256 parola özeti, kullanıcı profilleri, özel sözlük ve sıfır-içerik yerel denetim geçmişi)

## 3. Gereksinimler
- Python `3.11` – `3.13`
- Windows 10/11 (masaüstü uygulaması WebView2 Runtime ile çalışır; Windows 11'de yerleşik gelir)
- En az 8 GB RAM (16 GB önerilir; yerel `Qwen3-4B` çıkarımı için)

## 4. Kurulum Adımları
```powershell
git clone https://github.com/Levadyne/Demark.git
cd Demark

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[desktop,api,dev]"
```

Yerel model dosyalarını `models/` klasörüne yerleştirin:
- `models/tr_ner_onnx/` — BERTurk Int8 ONNX encoder
- `models/llama_bin/llama-server.exe` — Resmi `llama.cpp` Vulkan x64 ikilisi
- `models/Qwen3-4B-Q4_K_M.gguf` — Qwen3-4B Apache 2.0 GGUF ağırlığı

## 5. Ortam Değişkenleri (`.env.example`)
Proje varsayılan olarak sıfır yapılandırma ve sıfır harici API anahtarıyla çevrimdışı çalışır. İsteğe bağlı ayarlar [.env.example](.env.example) dosyasında tanımlıdır:

| Değişken | Açıklama | Varsayılan |
| :--- | :--- | :--- |
| `DEMARK_MODELS_DIR` | Yerel ONNX / GGUF / `llama-server` dizini | `./models` |
| `DEMARK_MODEL_PROFILE` | `model_config.yaml` içindeki aktif profil | `workstation_pro` |
| `DEMARK_USER_STORE_PATH` | Yerel kullanıcı ve denetim geçmişi dosyası | `~/.levadyne/users.json` |
| `DEMARK_API_HOST` | Yerel REST API dinleme adresi (yalnızca loopback önerilir) | `127.0.0.1` |
| `DEMARK_API_PORT` | Yerel REST API portu | `8000` |

## 6. Veritabanı / Yerel Veri Deposu Kurulumu
Harici bir veritabanı sunucusu kurulumu gerekmez. İlk açılışta `apps/desktop/user_store.py` tarafından `~/.levadyne/users.json` otomatik oluşturulur. Parolalar `PBKDF2-HMAC-SHA256` (200.000 iterasyon + 16 byte rastgele salt) ile saklanır. Örnek test belgeleri `benchmarks/datasets/` klasöründe hazırdır.

## 7. Çalıştırma
### Masaüstü Uygulaması (DEMARK)
```powershell
.\.venv\Scripts\python.exe run_desktop.py
```
### Komut Satırı (Toplu CLI)
```powershell
.\.venv\Scripts\python.exe -m apps.cli.main --input benchmarks/datasets/legal_litigation.txt --output ./cikti --profile legal
```
### Yerel REST API (AI Privacy Proxy)
```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.api.server:create_app --factory --host 127.0.0.1 --port 8000
```
API adresi: `http://127.0.0.1:8000/docs`

## 8. Build / Derleme
Windows için bağımsız masaüstü derlemesi (`dist/DEMARK/DEMARK.exe`):
```powershell
.\.venv\Scripts\python.exe build_demark.py
```
Docker ile yerel API derlemesi:
```powershell
docker build -f apps/api/Dockerfile -t demark-api .
```

## 9. Deploy (Yayınlama)
- **Web Tanıtım ve Canlı Deterministik Demo Sitesi (`docs/index.html`):** GitHub Pages üzerinden doğrudan `https://github.com/Levadyne/Demark` reposunun `main` dalındaki `/docs` klasöründen otomatik yayınlanır (`https://levadyne.github.io/Demark/`).
- **Masaüstü Ürünü:** `build_demark.py` ile üretilen tek klasörlük Windows paketi GitHub Releases üzerinden çevrimdışı indirilebilir olarak dağıtılır.

## 10. Test
Tüm 5 katmanı kapsayan 22 otomatik birim ve entegrasyon testi:
```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```
*(Testler mock reasoning runtime ile yerel GGUF ağırlığı olmadan da 5 saniyede çalışır.)*

## 11. Bilinen Sorunlar ve Kısıtlar
- **İlk Belge Model Yükleme Süresi:** 2.5 GB `Qwen3-4B` ağırlığı düşük VRAM'li dizüstü bilgisayarlarda ilk belgede ~12–20 sn RAM/GPU'ya yüklenir; sonraki belgelerde sıcak (warm) runtime sayesinde 0 sn başlangıç süresiyle çalışır.
- **Taranmış Görsel (OCR) PDF'ler:** Mevcut sürüm metin katmanı içeren dijital PDF'leri işler; taranmış resim PDF'leri için yerel OCR katmanı sonraki fazda planlanmaktadır.
- **Model Ağırlık Boyutu:** 2.5 GB GGUF dosyası GitHub/Mergen yükleme sınırlarını aştığı için kurulumda harici olarak `models/` klasörüne yerleştirilir.

## 12. Ekip ve İş Bölümü
- **Beytullah Erden** (*Arka-yüz Yazılım Geliştirme*, Anadolu Üniversitesi) — Sistem mimarisi, 5 katmanlı `levadyne_core` motoru (ingestion, deterministik tarayıcı, ONNX encoder, GBNF LLM orkestrasyonu, politika kalkanı, varlık grafı, PDF redaksiyonu), monokrom masaüstü arayüzü, CLI/API, test altyapısı ve web yayını.
