# Consensus İçtihat 1.6.0

Consensus İçtihat, Türk yargı kararlarında arama ve karar tam metnini alma araçlarını sunar. Sunucu kendi bilgisayarınızda çalışır. Yazılım MIT lisanslıdır ve API anahtarı istemez. Python 3.11 veya üzeri ve internet bağlantısı gerekir.

ZIP dosyasını açın. Kurulacak dosya `consensus_ictihat-1.6.0-py3-none-any.whl` adını taşır. Aşağıdaki komutları dosyanın bulunduğu klasörde çalıştırın.

## Windows PowerShell

```powershell
$ortam = Join-Path $env:LOCALAPPDATA "Consensus-Ictihat-MCP"
py -3 -m venv $ortam
& "$ortam\Scripts\python.exe" -m pip install --upgrade pip
& "$ortam\Scripts\python.exe" -m pip install --only-binary=:all: .\consensus_ictihat-1.6.0-py3-none-any.whl
Write-Output "$ortam\Scripts\python.exe"
```

## Mac Terminal

```bash
ortam="$HOME/.local/share/consensus-ictihat-mcp"
python3 -m venv "$ortam"
"$ortam/bin/python" -m pip install --upgrade pip
"$ortam/bin/python" -m pip install --only-binary=:all: ./consensus_ictihat-1.6.0-py3-none-any.whl
printf '%s\n' "$ortam/bin/python"
```

## MCP bağlantısı

MCP istemcisinde yerel bir stdio sunucusu ekleyin. Ad olarak `consensus-ictihat`, komut olarak kurulumun son satırında gösterilen tam Python yolunu kullanın. Argümanları sırayla `-I`, `-B`, `-X`, `utf8`, `-m`, `turk_hukuku_ictihat` olarak girin.

Bağlantıyı açın. Denemek için “Consensus İçtihat ile Yargıtay’da kira konusunda bir karar ara, ardından kararın tam metnini getir” yazın.


## Anlamına göre arama

Örneğin “Rekabet Kurulunda ‘ihale’ başlığıyla adayları bul. Rakiplerin ihalede tekliflerini birlikte hazırlamasına anlamca en yakın kararları sırala ve birincinin resmî PDF metnini getir” yazın. KVKK için “Biyometrik veri konusunda karar özeti ara, personelin parmak iziyle izlenmesine en yakın özeti aç” diyebilirsiniz.

Semantik arama yerel sözlükten konu terimleri seçer. Açıkça verdiğiniz `on_arama` ve seçilen konu terimleri resmî kaynağa gider. Olay anlatımını yerel model işler. Sözlükte konu bulunmadığında kısa bir ön arama terimi istenir. Her çağrı en çok dört sorgunun aynı numaralı sonuç sayfalarını birleştirir. Bedesten için her sorgudan en çok 24 aday alınır. Mükerrerler çıkarılır ve en çok 12 yargı kararının metni incelenir. KVKK, Rekabet ve AYM’de varsayılan sınır 16 kayıttır. Daha geniş tarama için `inceleme_limiti` ile 36’ya kadar kayıt seçebilirsiniz. Kaynağın hız sınırı uygulanır. Aynı yargı kararının metni on dakikalık zaman dilimlerinde yalnız çalışan sunucunun belleğinde yeniden kullanılır.

Yargı kararının ve KVKK özetinin pasajları konu terimleri ve anlam benzerliğiyle değerlendirilir. AYM karar metni numaralı paragraf, Rekabet Kurulu PDF’si sayfa düzeyinde taranır. Yargı kararında mahkemenin gerekçesi ayrıştırılamazsa kayıt araştırma adayı olarak gösterilir. Yeterli kanıt bulunmazsa liste boş döner. Sonuçta aday, incelenen ve okunamayan kayıt sayısı ile her eşleşmenin pasajı görünür. Bu sayılar taramanın kapsamını gösterir. Sonraki kaynak sayfası için `sayfa` değerini artırın.

İlk semantik aramada bilgisayar [multilingual-e5-small modelini](https://huggingface.co/Xenova/multilingual-e5-small) indirir. Yaklaşık 252 MB indirme gerekir. Sonraki aramalar modeli yerel önbellekten açar. Yavaş bağlantıda modeli kurulumdan hemen sonra hazırlayabilirsiniz.

Mac Terminal

```bash
"$ortam/bin/python" -c "from turk_hukuku_ictihat.semantik import model; model()"
```

Windows PowerShell

```powershell
& "$ortam\Scripts\python.exe" -c "from turk_hukuku_ictihat.semantik import model; model()"
```

Rekabet Kurulu kaydından resmî PDF'nin okunabilir metni gelir. KVKK, sayfasında yayımladığı karar özetini verir. Her iki durumda kaynak bağlantısı ve belge türü sonuçta yer alır.

## Araştırma ve doğrulama araçları

| İş | Kullanım |
|---|---|
| Yargı kararı | `ictihat_ara` ile künye, `karar_getir` ile kaynak metni alın. `semantik_ara` konuya uygun adayları pasajlarıyla sıralar. |
| Atıf denetimi | `atif_denetle` bir karar kimliğine ait resmî metinde alıntıyı harf ve boşluklarıyla birebir arar. Yargıtay ve Danıştay gibi kararların başlığındaki esas ve karar numaralarını ayrı sınar. Metin içindeki başka bir karar numarası başlıktaki künyeyi doğrulamaz. |
| Emsal karşılaştırma | `emsalleri_karsilastir` aynı kaynaktan iki ile beş kararın başlığını ve açıkça işaretlenmiş sonuç bölümünü gösterir. Tespit edilemeyen bölüm boş döner. |
| Kurum kararları | `kurum_karari_ara` ve `kurum_karari_getir` Rekabet Kurulunun PDF metnini veya KVKK’nın yayımladığı özeti verir. |
| KİK | `kik_karar_ara` Kurumun açık duyuru dizininde, başlığında kurul karar numarası bulunan kayıtları tarar. `kik_karar_getir` duyurudaki PDF ile numarayı eşleştirir. EKAP’ın yayımladığı doğrudan karar bağlantısını verirseniz uyuşmazlık kararının metnini de açar. Arama bütün EKAP uyuşmazlık arşivini kapsamaz. |
| AİHM | `aihm_ara` HUDOC hükümlerini başvuru numarası, metin veya dava adıyla arar. Varsayılan dil İngilizcedir. Fransızca, Türkçe veya tüm diller seçilebilir. `aihm_getir` seçilen dilde yayımlanan metni getirir. |
| Mevzuat | `mevzuat_ara` ad veya numarayla resmî düzenlemeyi bulur. `mevzuat_getir` metnin tamamını veya madde numarası verilirse yalnız o maddeyi getirir. |
| Resmî Gazete | `resmi_gazete_fihrist` tarihe göre sayının bağlantılı düzenlemelerini listeler. `resmi_gazete_getir` seçilen yazıyı o fihrist üzerinden açar. Mükerrer sayı için sıra numarasını girin. |

## Becerileri kurma

ZIP içindeki `skills` klasöründe her becerinin kendi klasörü vardır. Kullanmak istediğiniz becerinin klasörünü ekleriyle birlikte aşağıdaki dizinlerden kullandığınız uygulamaya karşılık gelene kopyalayın. Windows’ta başlangıç klasörü kullanıcı profiliniz, Mac’te ev klasörünüzdür. Aynı adlı bir beceri varsa önce sürümleri karşılaştırın. Ardından yeni bir oturum açın.

| Uygulama | Kullanıcı profilindeki dizin |
|---|---|
| Codex | `.agents/skills` |
| Claude Code | `.claude/skills` |
| Antigravity | `.gemini/config/skills` |

Bazı beceriler başka bir beceriye veya harici hizmete başvurur. Bir becerinin gereksinimlerini kendi SKILL.md dosyasında görebilirsiniz. Eklenti adıyla belirtilen bir yardımcı beceriyi katalogdaki kısa adıyla bulabilirsiniz.

## Sigorta Tahkim ve mevzuat içinde arama

“Sigorta Tahkim karar dergilerini listele. 67. sayıda değer kaybı ifadesini ara ve eşleşen sayfanın metnini aç.” Arama bir dergide çalışır. Sayfa numarası PDF'deki fiziksel sıradır. İçindekiler ve taraf beyanları da eşleşebilir. Kararın gerekçesini ve devam sayfalarını kontrol edin. Metin alınamayan sayfalar ayrıca bildirilir.

“Türk Borçlar Kanunu'nu numarasıyla bul, metni içinde yazılı olarak ifadesini ara.” Araç seçilen mevzuatın yayımlanan metnindeki eşleşmeleri, kaynak pasajlarıyla sayfalar.

## Lehe ve aleyhe emsal araması

“Kiraya veren adi yazılı tahliye taahhüdüne dayanıyor. Kiracının düzenleme tarihine açıkça itiraz edip etmediği tartışmalı. İtirazın kaldırılması talebi için iki tarafın en güçlü emsallerini bul ve gerekçe paragraflarını aynen göster.”

`lehe_aleyhe_emsal_ara` aracında `olay` cihazda kalır. Resmî aramaya gönderilen `konu_ifadesi` ve `talep` alanlarına yalnız genel hukuk terimleri yazın. Örnekte bu alanlar “tahliye taahhüdü” ve “itirazın kaldırılması” olur. `bakis` için talep eden veya talebe karşı taraf seçilir.

Araç birden fazla sorgunun adaylarını birleştirir. Her kararın tam metnindeki esas ve karar numaralarını arama kaydıyla karşılaştırır. Yargıtay hukuk dairesinin veya Hukuk Genel Kurulunun bozma veya onama gerekçesinde istenen sonucun açıkça benimsendiği örnekleri getirir. Kaynağın kendisini tekrar okumak için sonuçtaki bağlantıyı açın. İki kararın farklı sonuca varmasına yol açan somut olguyu gerekçelerden karşılaştırın.

Sıralama incelenen adaylar içindir. Yalnız genel bir onama ifadesi içeren kararlar, karışık hükümler ve açık yön belirlenemeyen metinler bu sürümün kapsamı dışındadır. Bir yönde boş sonuç veya kaynak kesintisi varsa yanıt bunu gösterir. İstemcide araç adları tek tek seçiliyorsa yeni aracı da etkinleştirin.

SPK ve Reklam Kurulu için önce `kurum_bultenleri_listele` ile yıl ve katalog sayfası seçilir. Dönen sayıyı ve katalog sayfasını `kurum_bulteninde_ara` aracına verin. Eşleşen PDF sayfası ve resmî bağlantı görünür. Metin katmanı bulunmayan sayfalar ayrıca bildirilir.
