---
name: buro-evrak-tasnifi
description: "İndirilen evrak ve büro dosyalarını taşımadan sınıflandırmak, birebir kopyaları bulmak ve klasör planı çıkarmak için kullan."
---

# Evrak tasnifi

Yalnızca belirtilen klasör için `python3 "$HOME/.Codex/skills/buro-evrak-tasnifi/scripts/incele.py" "KLASÖR"` çalıştır. Betik doğrudan klasördeki normal dosyaları tarar, alt dizinlere inmez. Uzantıdan tür önerir, aynı boyutlu dosyaları SHA-256 ile karşılaştırır. Bulut dosyaları varsa indirmeye yol açmadan önce yerel kapsamı belirle. Yollardaki kişisel bilgileri çıktı özetinde maskele.

İş kodu biliniyorsa aktif iş veya arşiv altında belge türüne göre en fazla birkaç katman öner. Bilinmeyen aidiyeti inceleme listesine ayır. Aynı içerik farklı dosyalarda gerekli olabilir. Kopya bulgusunu silme yetkisi sayma. Aynı adlı farklı sürümleri ayır. Taşımadan önce kaynak, hedef, çakışma ve geri alma planını göster.
