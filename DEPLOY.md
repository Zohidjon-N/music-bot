# Oracle Cloud'ga deploy (Ubuntu)

1. VCN Security List'da 80 va 443 portlarini oching, DuckDNS domenini server IP'siga bog'lang.
2. `curl -fsSL https://get.docker.com | sudo sh`
3. Loyiha papkasida `.env` yarating: `BOT_TOKEN`, `DOMAIN`, `WEBAPP_URL=https://<domen>`.
4. Cookie (`up` dan OLDIN, fayl mavjud bo'lishi shart):

       mkdir -p secrets && touch secrets/cookies.txt   # yoki o'z faylingizni ko'chiring
       sudo chown 1000 secrets/cookies.txt && sudo chmod 400 secrets/cookies.txt

5. Tekshiruv:

       sudo docker compose build
       sudo docker compose run --rm api python -c "from main import yt_resolve; print(yt_resolve('dQw4w9WgXcQ')['mime'])"

6. `audio/mp4` chiqsa: Render'dagi servisni to'xtating, keyin `sudo docker compose up -d`.
   BotFather'da Menu Button manzilini yangilang.

Log: `sudo docker compose logs -f api bot`
Yangilash: `git pull && sudo docker compose build --pull --no-cache && sudo docker compose up -d`
