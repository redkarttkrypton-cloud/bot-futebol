import os
import time
import unicodedata
import requests
import cairosvg
from io import BytesIO
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont

FOOTBALL_API_KEY = os.environ["FOOTBALL_API_KEY"]
RAPIDAPI_KEY = os.environ.get("RAPIDAPI_KEY", "")
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

CACHE_EMBLEMAS = {}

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

# Nomes exatos das paginas na Wikipedia em ingles para acertar no emblema oficial
WIKI_EQUIPAS = {
    "sc braga": "S.C. Braga",
    "brann": "SK Brann",
    "fk jablonec": "FK Jablonec",
    "trabzonspor": "Trabzonspor",
    "olympique de marseille": "Olympique de Marseille",
    "celta vigo": "RC Celta de Vigo",
    "bayer leverkusen": "Bayer 04 Leverkusen",
    "besiktas": "Beşiktaş J.K.",
    "ofi crete": "OFI Crete F.C.",
    "benfica": "S.L. Benfica",
    "fc porto": "FC Porto",
    "sporting cp": "Sporting CP",
    "vitoria sc": "Vitória S.C.",
    "torreense": "S.C.U. Torreense",
    "real sociedad": "Real Sociedad",
    "az alkmaar": "AZ Alkmaar",
    "sturm graz": "SK Sturm Graz",
    "nk celje": "NK Celje",
    "olympiacos": "Olympiacos F.C.",
    "rennes": "Stade Rennais F.C.",
    "dinamo zagreb": "GNK Dinamo Zagreb",
    "jagiellonia": "Jagiellonia Białystok",
    "crystal palace": "Crystal Palace F.C.",
    "omonia nicosia": "AC Omonia",
    "celtic": "Celtic F.C.",
    "hapoel beer sheva": "Hapoel Be'er Sheva F.C.",
    "juventus": "Juventus FC",
    "fc ararat-armenia": "FC Ararat-Armenia",
    "n.e.c. nijmegen": "NEC Nijmegen",
    "anderlecht": "R.S.C. Anderlecht",
    "hoffenheim": "TSG 1899 Hoffenheim",
    "lyon": "Olympique Lyonnais",
    "union st. gilloise": "Royale Union Saint-Gilloise",
    "levski sofia": "PFC Levski Sofia",
    "lillestrom": "Lillestrøm SK",
    "lech poznan": "Lech Poznań",
    "ferencvaros": "Ferencvárosi TC",
    "bournemouth": "AFC Bournemouth",
    "viktoria plzen": "FC Viktoria Plzeň",
    "red bull salzburg": "FC Red Bull Salzburg",
    "sparta praha": "AC Sparta Prague",
    "ac milan": "AC Milan",
    "sunderland": "Sunderland A.F.C.",
    "freiburg": "SC Freiburg",
    "panathinaikos": "Panathinaikos F.C.",
    "riga": "Riga FC",
    "atalanta": "Atalanta BC",
    "getafe": "Getafe CF",
    "inter escaldes": "Inter Club d'Escaldes",
    "fc copenhagen": "F.C. Copenhagen",
    "fc lugano": "FC Lugano",
    "stvv": "Sint-Truidense V.V.",
    "ajax": "AFC Ajax",
    "hnk hajduk split": "HNK Hajduk Split",
    "fc nordsjælland": "FC Nordsjælland",
    "hearts": "Heart of Midlothian F.C.",
    "borac banjaluka": "FK Borac Banja Luka",
    "fc thun": "FC Thun",
    "kaa gent": "K.A.A. Gent",
    "brighton": "Brighton & Hove Albion F.C.",
    "monaco": "AS Monaco FC",
    "aarhus": "Aarhus Gymnastikforening",
    "twente": "FC Twente",
    "kairat almaty": "FC Kairat",
    "cs universitatea craiova": "CS Universitatea Craiova",
    "lincoln red imps": "Lincoln Red Imps F.C.",
    "fc midtjylland": "FC Midtjylland",
    "kups": "Kuopion Palloseura",
    "cska sofia": "PFC CSKA Sofia",
    "fc iberia 1999": "FC Iberia 1999",
    "fk crvena zvezda": "Red Star Belgrade",
    "mjällby aif": "Mjällby AIF",
    "pafos fc": "Pafos FC",
    "kf egnatia": "KF Egnatia",
    "kauno zalgiris": "FK Kauno Žalgiris",
}


def remover_acentos(texto):
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )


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
                        "id": home.get("id"),
                        "name": home.get("name", "Casa"),
                        "shortName": home.get("name", "Casa"),
                        "crest": None
                    },
                    "awayTeam": {
                        "id": away.get("id"),
                        "name": away.get("name", "Fora"),
                        "shortName": away.get("name", "Fora"),
                        "crest": None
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


def criar_escudo_padrao(nome_equipa):
    img = Image.new("RGBA", (240, 240), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([15, 15, 225, 225], fill=(28, 42, 74, 255), outline=(255, 204, 0, 255), width=6)
    palavras = [p for p in nome_equipa.split() if len(p) > 2] or nome_equipa.split()
    iniciais = "".join(p[0] for p in palavras[:2]).upper() or "FC"
    try:
        fonte = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72)
    except Exception:
        fonte = ImageFont.load_default()
    draw.text((120, 120), iniciais, font=fonte, fill=(255, 255, 255), anchor="mm")
    return img


def procurar_emblema_wikipedia(nome_equipa):
    # A API da Wikipedia exige um User-Agent identificativo para nunca bloquear
    headers = {
        "User-Agent": "BotFutebolCartazes/1.0 (https://sembloqueios.com; contato@sembloqueios.com)"
    }
    chave = nome_equipa.strip().lower()
    titulo_direto = WIKI_EQUIPAS.get(chave)

    # 1. Tentar titulo exato se estiver no dicionario
    if titulo_direto:
        try:
            url_summary = f"https://en.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(titulo_direto)}"
            resp = requests.get(url_summary, headers=headers, timeout=10)
            if resp.status_code == 200:
                dados = resp.json()
                img_url = dados.get("originalimage", {}).get("source") or dados.get("thumbnail", {}).get("source")
                if img_url:
                    return img_url
        except Exception:
            pass

    # 2. Pesquisa dinamica na Wikipedia para qualquer outra equipa do mundo
    for query in [f"{nome_equipa} F.C.", f"{nome_equipa} football club", nome_equipa]:
        try:
            url_search = (
                "https://en.wikipedia.org/w/api.php"
                f"?action=query&generator=search&gsrsearch={requests.utils.quote(query)}"
                "&gsrlimit=3&prop=pageimages&piprop=original|thumbnail&pithumbsize=300&format=json"
            )
            resp = requests.get(url_search, headers=headers, timeout=10)
            if resp.status_code == 200:
                pages = resp.json().get("query", {}).get("pages", {})
                for page in sorted(pages.values(), key=lambda x: x.get("index", 99)):
                    titulo = page.get("title", "").lower()
                    if any(p in titulo for p in ["f.c.", "fc", "club", "sport", "athletic", "united", "city", "real", "sporting", "benfica", "porto", "ajax", "milan", "juventus", "monaco", "braga", "lyon", "rennes"]):
                        img_url = page.get("original", {}).get("source") or page.get("thumbnail", {}).get("source")
                        if img_url and not img_url.lower().endswith(".jpg"):
                            return img_url
                # Se nenhum tiver sufixo, apanha o primeiro resultado que tenha imagem PNG/SVG
                for page in sorted(pages.values(), key=lambda x: x.get("index", 99)):
                    img_url = page.get("original", {}).get("source") or page.get("thumbnail", {}).get("source")
                    if img_url and (img_url.lower().endswith(".png") or img_url.lower().endswith(".svg")):
                        return img_url
        except Exception:
            pass

    return None


def descarregar_emblema(url_emblema, nome_equipa=""):
    chave_cache = (url_emblema or nome_equipa).lower()
    if chave_cache in CACHE_EMBLEMAS:
        return CACHE_EMBLEMAS[chave_cache].copy()

    if not url_emblema and nome_equipa:
        url_emblema = procurar_emblema_wikipedia(nome_equipa)

    if not url_emblema:
        print(f"  [Sem logo na Wiki] {nome_equipa} -> escudo iniciais")
        escudo = criar_escudo_padrao(nome_equipa)
        CACHE_EMBLEMAS[chave_cache] = escudo
        return escudo.copy()

    headers = {
        "User-Agent": "BotFutebolCartazes/1.0 (https://sembloqueios.com; contato@sembloqueios.com)"
    }

    try:
        resp = requests.get(url_emblema, headers=headers, timeout=12)
        if resp.status_code != 200 or not resp.content:
            print(f"  [Falha download HTTP {resp.status_code}] {nome_equipa}")
            escudo = criar_escudo_padrao(nome_equipa)
            CACHE_EMBLEMAS[chave_cache] = escudo
            return escudo.copy()

        conteudo = resp.content
        if url_emblema.lower().endswith(".svg") or b"<svg" in conteudo[:300].lower():
            conteudo = cairosvg.svg2png(bytestring=conteudo, output_width=260, output_height=260)

        img = Image.open(BytesIO(conteudo)).convert("RGBA")
        img.thumbnail((250, 250), Image.Resampling.LANCZOS)
        CACHE_EMBLEMAS[chave_cache] = img
        print(f"  [Logo OK] {nome_equipa}")
        return img.copy()
    except Exception as e:
        print(f"  [Erro imagem {nome_equipa}]: {e}")
        escudo = criar_escudo_padrao(nome_equipa)
        CACHE_EMBLEMAS[chave_cache] = escudo
        return escudo.copy()


def obter_fonte_ajustada(draw, texto, largura_max=430, tamanho_inicial=38):
    tamanho = tamanho_inicial
    while tamanho >= 22:
        try:
            fonte = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", tamanho)
        except Exception:
            return ImageFont.load_default()
        bbox = draw.textbbox((0, 0), texto, font=fonte)
        if (bbox[2] - bbox[0]) <= largura_max:
            return fonte
        tamanho -= 2
    return fonte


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

    logo_casa = descarregar_emblema(jogo["homeTeam"].get("crest"), jogo["homeTeam"]["name"])
    logo_fora = descarregar_emblema(jogo["awayTeam"].get("crest"), jogo["awayTeam"]["name"])

    cartaz.paste(logo_casa, (280 - logo_casa.width // 2, 470 - logo_casa.height // 2), logo_casa)
    cartaz.paste(logo_fora, (800 - logo_fora.width // 2, 470 - logo_fora.height // 2), logo_fora)

    draw.text((largura / 2, 470), "VS", font=fonte_grande, fill=(255, 204, 0), anchor="mm")

    fonte_casa = obter_fonte_ajustada(draw, casa.upper(), largura_max=430, tamanho_inicial=38)
    fonte_fora = obter_fonte_ajustada(draw, fora.upper(), largura_max=430, tamanho_inicial=38)

    draw.text((280, 670), casa.upper(), font=fonte_casa, fill=(255, 255, 255), anchor="mm")
    draw.text((800, 670), fora.upper(), font=fonte_fora, fill=(255, 255, 255), anchor="mm")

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
        f" 📧 kryptongeral@protonmail.com"
        f"📱 WhatsApp: wa.me/351962497987"
        f"📱 Telegram: @suporte_noblock"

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
