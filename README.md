mkdir -p .github/workflows

cat << 'EOF' > bot_automatico.py
import os
import requests
import cairosvg
from io import BytesIO
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

FOOTBALL_API_KEY = os.environ["FOOTBALL_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

LIGAS = ["PPL", "CL", "PL", "PD"]


def obter_jogos_hoje():
    hoje = datetime.now().strftime("%Y-%m-%d")
    headers = {"X-Auth-Token": FOOTBALL_API_KEY}
    todos_jogos = []

    for liga in LIGAS:
        url = f"https://api.football-data.org/v4/competitions/{liga}/matches?dateFrom={hoje}&dateTo={hoje}"
        resposta = requests.get(url, headers=headers, timeout=15)
        if resposta.status_code == 200:
            jogos = resposta.json().get("matches", [])
            todos_jogos.extend(jogos)
        else:
            print(f"Aviso na liga {liga}: {resposta.status_code}")

    return todos_jogos


def descarregar_emblema(url_emblema):
    if not url_emblema:
        return Image.new("RGBA", (260, 260), (255, 255, 255, 0))
    try:
        resp = requests.get(url_emblema, timeout=10)
        conteudo = resp.content
        if url_emblema.lower().endswith(".svg") or b"<svg" in conteudo[:200].lower():
            conteudo = cairosvg.svg2png(bytestring=conteudo, output_width=260, output_height=260)
        img = Image.open(BytesIO(conteudo)).convert("RGBA")
        img.thumbnail((260, 260), Image.Resampling.LANCZOS)
        return img
    except Exception as e:
        print(f"Aviso ao carregar emblema ({url_emblema}): {e}")
        return Image.new("RGBA", (260, 260), (255, 255, 255, 0))


def criar_cartaz_automatico(jogo):
    largura, altura = 1080, 1080
    cartaz = Image.new("RGBA", (largura, altura), (12, 18, 32, 255))
    draw = ImageDraw.Draw(cartaz)
    for y in range(altura):
        cor_r = int(12 + (y / altura) * 18)
        cor_g = int(18 + (y / altura) * 35)
        cor_b = int(32 + (y / altura) * 60)
        draw.line([(0, y), (largura, y)], fill=(cor_r, cor_g, cor_b, 255))

    try:
        fonte_grande = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 80)
        fonte_media = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 38)
        fonte_pequena = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
    except Exception:
        fonte_grande = fonte_media = fonte_pequena = ImageFont.load_default()

    casa = jogo["homeTeam"].get("shortName") or jogo["homeTeam"]["name"]
    fora = jogo["awayTeam"].get("shortName") or jogo["awayTeam"]["name"]
    competicao = jogo["competition"]["name"]
    hora = jogo["utcDate"][11:16].replace(":", "H")

    draw.text((largura / 2, 130), "MATCH DAY", font=fonte_grande, fill=(255, 255, 255), anchor="mm")
    draw.text((largura / 2, 210), competicao.upper(), font=fonte_pequena, fill=(255, 204, 0), anchor="mm")

    logo_casa = descarregar_emblema(jogo["homeTeam"].get("crest"))
    logo_fora = descarregar_emblema(jogo["awayTeam"].get("crest"))

    cartaz.paste(logo_casa, (280 - logo_casa.width // 2, 470 - logo_casa.height // 2), logo_casa)
    cartaz.paste(logo_fora, (800 - logo_fora.width // 2, 470 - logo_fora.height // 2), logo_fora)

    draw.text((largura / 2, 470), "VS", font=fonte_grande, fill=(255, 204, 0), anchor="mm")

    draw.text((280, 670), casa.upper(), font=fonte_media, fill=(255, 255, 255), anchor="mm")
    draw.text((800, 670), fora.upper(), font=fonte_media, fill=(255, 255, 255), anchor="mm")

    draw.rounded_rectangle([320, 800, 760, 890], radius=20, fill=(255, 204, 0))
    draw.text((largura / 2, 845), f"HOJE • {hora} (UTC)", font=fonte_media, fill=(12, 18, 32), anchor="mm")

    draw.text((largura / 2, 1010), "@Desportohoje", font=fonte_pequena, fill=(180, 190, 210), anchor="mm")

    caminho_img = f"jogo_{jogo['id']}.png"
    cartaz.convert("RGB").save(caminho_img, "PNG")
    return caminho_img, casa, fora, hora, competicao


def enviar_telegram(caminho_img, casa, fora, hora, competicao):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    legenda = (
        f"⚽ DIA DE JOGO • {competicao.upper()}\n\n"
        f"🆚 {casa} vs {fora}\n"
        f"⏰ Início: {hora} (UTC)\n\n"
        f"📲 Segue: @Desportohoje"
    )
    with open(caminho_img, "rb") as img:
        resp = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "caption": legenda},
            files={"photo": img},
            timeout=20
        )
    if resp.status_code != 200:
        print("Erro Telegram:", resp.text)


if __name__ == "__main__":
    jogos = obter_jogos_hoje()
    if not jogos:
        print("Nenhum jogo encontrado para hoje nas ligas selecionadas.")
    for jogo in jogos:
        img, casa, fora, hora, comp = criar_cartaz_automatico(jogo)
        enviar_telegram(img, casa, fora, hora, comp)
        print(f"Publicado: {casa} vs {fora}")
EOF

cat << 'EOF' > .github/workflows/publicar.yml
name: Publicar Jogos do Dia

on:
  schedule:
    - cron: '0 9 * * *'
  workflow_dispatch:

jobs:
  executar-bot:
    runs-on: ubuntu-latest
    steps:
      - name: Descarregar codigo
        uses: actions/checkout@v4

      - name: Configurar Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Instalar bibliotecas
        run: pip install requests pillow cairosvg

      - name: Correr bot de futebol
        env:
          FOOTBALL_API_KEY: ${{ secrets.FOOTBALL_API_KEY }}
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
        run: python bot_automatico.py
EOF

git add .
git commit -m "Adicionar bot de futebol e agendamento diario"
git push
