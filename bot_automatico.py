import os
import time
import requests
import cairosvg
from io import BytesIO
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont

FOOTBALL_API_KEY = os.environ["FOOTBALL_API_KEY"]
RAPIDAPI_KEY = os.environ.get("RAPIDAPI_KEY", "")
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# 1. Competicoes da football-data.org (Plano Gratuito)
LIGAS_PERMITIDAS = {
    "PPL",  # Primeira Liga (Portugal)
    "CL",   # UEFA Champions League
    "PL",   # Premier League (Inglaterra)
    "ELC",  # Championship (Inglaterra)
    "PD",   # La Liga (Espanha)
    "BL1",  # Bundesliga (Alemanha)
    "FL1",  # Ligue 1 (Franca)
    "SA",   # Serie A (Italia)
    "DED",  # Eredivisie (Paises Baixos)
    "BSA",  # Brasileirao Serie A
    "EC",   # Campeonato da Europa (Euro)
    "WC",   # Mundial FIFA
}

# 2. IDs das competicoes extra no RapidAPI (ID: Nome a mostrar no cartaz)
LIGAS_RAPIDAPI_IDS = {
    573: "UEFA Europa League",
    7685: "UEFA Conference League",
    8: "FA Cup",
    138: "Copa del Rey",
    141: "Coppa Italia",
    185: "Taça de Portugal",
    9405: "Taça da Liga",
}


def obter_jogos_football_data():
    headers = {"X-Auth-Token": FOOTBALL_API_KEY}
    url = "https://api.football-data.org/v4/matches"

    resposta = requests.get(url, headers=headers, timeout=15)
    if resposta.status_code != 200:
        print(f"Aviso football-data.org: {resposta.status_code} - {resposta.text}")
        return []

    todos = resposta.json().get("matches", [])
    filtrados = [
        j for j in todos
        if j.get("competition", {}).get("code") in LIGAS_PERMITIDAS
    ]
    print(f"football-data.org -> {len(filtrados)} jogos encontrados")
    return filtrados


def obter_jogos_rapidapi():
    if not RAPIDAPI_KEY:
        print("RAPIDAPI_KEY nao configurada.")
        return []

    agora_utc = datetime.now(timezone.utc)
    hoje_utc_str = agora_utc.strftime("%Y-%m-%d")

    datas_consulta = [
        agora_utc.strftime("%Y%m%d"),
        (agora_utc + timedelta(days=1)).strftime("%Y%m%d"),
    ]

    url = "https://free-api-live-football-data.p.rapidapi.com/football-get-matches-by-date"
    headers = {
        "x-rapidapi-key": RAPIDAPI_KEY,
        "x-rapidapi-host": "free-api-live-football-data.p.rapidapi.com"
    }

    jogos_convertidos = []
    ids_vistos = set()

    for data_ymd in datas_consulta:
        try:
            resposta = requests.get(url, headers=headers, params={"date": data_ymd}, timeout=15)
            if resposta.status_code != 200:
                print(f"Aviso RapidAPI ({data_ymd}): {resposta.status_code}")
                continue

            lista_jogos = resposta.json().get("response", {}).get("matches", [])

            for m in lista_jogos:
                match_id = m.get("id")
                if match_id in ids_vistos:
                    continue

                tempo_raw = m.get("time", "")
                try:
                    dt_utc = datetime.fromisoformat(tempo_raw).astimezone(timezone.utc)
                    data_jogo_utc = dt_utc.strftime("%Y-%m-%d")
                    utc_str = dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
                except Exception:
                    continue

                if data_jogo_utc != hoje_utc_str:
                    continue

                liga_id = m.get("leagueId")
                if liga_id not in LIGAS_RAPIDAPI_IDS:
                    continue

                ids_vistos.add(match_id)
                home = m.get("home", {})
                away = m.get("away", {})
                nome_liga = LIGAS_RAPIDAPI_IDS[liga_id]

                jogos_convertidos.append({
                    "id": f"rapid_{match_id}",
                    "utcDate": utc_str,
                    "competition": {"name": nome_liga},
                    "homeTeam": {
                        "name": home.get("name", "Casa"),
                        "shortName": home.get("name", "Casa"),
                        "crest": f"https://images.fotmob.com/image_resources/logo/teamlogo/{home.get('id')}.png" if home.get("id") else None
                    },
                    "awayTeam": {
                        "name": away.get("name", "Fora"),
                        "shortName": away.get("name", "Fora"),
                        "crest": f"https://images.fotmob.com/image_resources/logo/teamlogo/{away.get('id')}.png" if away.get("id") else None
                    }
                })
        except Exception as e:
            print(f"Erro ao consultar RapidAPI ({data_ymd}): {e}")

    print(f"RapidAPI -> {len(jogos_convertidos)} jogos encontrados")
    return jogos_convertidos


def obter_todos_os_jogos_hoje():
    hoje = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"Data UTC no servidor: {hoje}")

    jogos_fd = obter_jogos_football_data()
    jogos_ra = obter_jogos_rapidapi()

    vistos = set()
    combinados = []
    for j in jogos_fd + jogos_ra:
        chave = (j["homeTeam"]["name"].lower(), j["awayTeam"]["name"].lower())
        if chave not in vistos:
            vistos.add(chave)
            combinados.append(j)

    print(f"Total combinado de jogos para publicar: {len(combinados)}")
    return combinados


def descarregar_emblema(url_emblema):
    if not url_emblema:
        return Image.new("RGBA", (260, 260), (255, 255, 255, 0))
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url_emblema, headers=headers, timeout=10)
        if resp.status_code != 200:
            return Image.new("RGBA", (260, 260), (255, 255, 255, 0))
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

    draw.text((largura / 2, 1010), "sembloqueios.com", font=fonte_pequena, fill=(180, 190, 210), anchor="mm")

    caminho_img = f"jogo_{jogo['id']}.png"
    cartaz.convert("RGB").save(caminho_img, "PNG")
    return caminho_img, casa, fora, hora, competicao


def enviar_telegram(caminho_img, casa, fora, hora, competicao):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    legenda = (
        f"⚽ DIA DE JOGO • {competicao.upper()}\n\n"
        f"🆚 {casa} vs {fora}\n"
        f"⏰ Início: {hora} (UTC)\n\n"
        f"📢 https://sembloqueios.com"
    )
    for tentativa in range(1, 4):
        try:
            with open(caminho_img, "rb") as img:
                resp = requests.post(
                    url,
                    data={"chat_id": TELEGRAM_CHAT_ID, "caption": legenda},
                    files={"photo": img},
                    timeout=25
                )
            if resp.status_code == 200:
                return True
            print(f"Aviso Telegram (tentativa {tentativa}): {resp.status_code} - {resp.text}")
        except Exception as e:
            print(f"Erro de ligacao Telegram (tentativa {tentativa}): {e}")
        time.sleep(3)
    return False


if __name__ == "__main__":
    jogos = obter_todos_os_jogos_hoje()
    if not jogos:
        print("Nenhum jogo encontrado para hoje nas ligas selecionadas.")
    for jogo in jogos:
        img, casa, fora, hora, comp = criar_cartaz_automatico(jogo)
        sucesso = enviar_telegram(img, casa, fora, hora, comp)
        if os.path.exists(img):
            os.remove(img)
        if sucesso:
            print(f"Publicado: {casa} vs {fora}")
        else:
            print(f"Falhou envio: {casa} vs {fora}")
        time.sleep(1.5)
