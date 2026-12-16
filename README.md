# yurtnet-menus

KYK yurtlarının kahvaltı ve akşam yemeği menüleri, il il, JSON olarak. YurtNet uygulaması menüyü buradan okur.

Resmî değildir. Veri [kykyurtmenu.com](https://kykyurtmenu.com) sitesinden alınır ve yurduna göre farklı olabilir. Sitenin sahibiyseniz ve verinin burada durmasını istemiyorsanız bir issue açın, kaldırılır.

- `menus/index.json`: hangi il için hangi aylar var
- `menus/<yyyy-MM>/<il>.json`: o ilin o ayki menüsü
- `fetch_menus.py`: veriyi güncelleyen script (bağımlılığı yok)
- `.github/workflows/update.yml`: scripti her pazartesi çalıştırır, elle de başlatılabilir

Her gün `breakfast` ve/veya `dinner` içerir. Öğün bir kalem listesidir; seçmeli kalem iç listedir: `["Düğün Çorba", "Mahluta Çorba"]`.
