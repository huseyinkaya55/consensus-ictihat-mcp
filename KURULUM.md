# Consensus İçtihat 1.1.0

Consensus İçtihat, Türk yargı kararlarında arama ve karar tam metnini alma araçlarını sunar. Sunucu kendi bilgisayarınızda çalışır. Yazılım MIT lisanslıdır ve API anahtarı istemez. Python 3.11 veya üzeri ve internet bağlantısı gerekir.

ZIP dosyasını açın. Kurulacak dosya `consensus_ictihat-1.1.0-py3-none-any.whl` adını taşır. Aşağıdaki komutları dosyanın bulunduğu klasörde çalıştırın.

## Windows PowerShell

```powershell
$ortam = Join-Path $env:LOCALAPPDATA "Consensus-Ictihat-MCP"
py -3 -m venv $ortam
& "$ortam\Scripts\python.exe" -m pip install --upgrade pip
& "$ortam\Scripts\python.exe" -m pip install --only-binary=:all: .\consensus_ictihat-1.1.0-py3-none-any.whl
Write-Output "$ortam\Scripts\python.exe"
```

## Mac Terminal

```bash
ortam="$HOME/.local/share/consensus-ictihat-mcp"
python3 -m venv "$ortam"
"$ortam/bin/python" -m pip install --upgrade pip
"$ortam/bin/python" -m pip install --only-binary=:all: ./consensus_ictihat-1.1.0-py3-none-any.whl
printf '%s\n' "$ortam/bin/python"
```

## MCP bağlantısı

MCP istemcisinde yerel bir stdio sunucusu ekleyin. Ad olarak `consensus-ictihat`, komut olarak kurulumun son satırında gösterilen tam Python yolunu kullanın. Argümanları sırayla `-I`, `-B`, `-X`, `utf8`, `-m`, `turk_hukuku_ictihat` olarak girin.

Bağlantıyı açın. Denemek için “Consensus İçtihat ile Yargıtay’da kira konusunda bir karar ara, ardından kararın tam metnini getir” yazın. Araç adları `ictihat_ara` ve `karar_getir` olarak görünür.

## Becerileri kurma

ZIP içindeki `skills` klasöründe her becerinin kendi klasörü vardır. Kullanmak istediğiniz becerinin klasörünü ekleriyle birlikte aşağıdaki dizinlerden kullandığınız uygulamaya karşılık gelene kopyalayın. Windows’ta başlangıç klasörü kullanıcı profiliniz, Mac’te ev klasörünüzdür. Aynı adlı bir beceri varsa önce sürümleri karşılaştırın. Ardından yeni bir oturum açın.

| Uygulama | Kullanıcı profilindeki dizin |
|---|---|
| Codex | `.agents/skills` |
| Claude Code | `.claude/skills` |
| Antigravity | `.gemini/config/skills` |

Bazı beceriler başka bir beceriye veya harici hizmete başvurur. Bir becerinin gereksinimlerini kendi SKILL.md dosyasında görebilirsiniz. Eklenti adıyla belirtilen bir yardımcı beceriyi katalogdaki kısa adıyla bulabilirsiniz.
