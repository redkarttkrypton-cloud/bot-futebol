import os
import time
import requests
import cairosvg
from io import BytesIO
from datetime import datetime, timezone
from PIL import Image, ImageDraw, ImageFont

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# IDs oficiais no TheSportsDB (Plano Gratuito - chave publica "3")
CAMPEONATOS_MOTORIZADOS = {
    4370: {
        "nome": "FORMULA 1",
        "cor_destaque": (225, 6, 0),      # Vermelho F1
        "cor_fundo_1": (15, 15, 22),
        "cor_fundo_2": (38, 16, 24),
        "wiki_logo": "Formula_One",
    },
    4407: {
        "nome": "MOTOGP",
        "cor_destaque": (255, 180, 0),    # Dourado/Laranja MotoGP
        "cor_fundo_1": (14, 18, 28),
        "cor_fundo_2": (28, 36, 54),
        "wiki_logo": "MotoGP",
    },
    4409: {
        "nome": "WRC • RALLY",
        "cor_destaque": (0, 210, 106),    # Verde WRC
        "cor_fundo_1": (12, 22, 24),
        "cor_fundo_2": (20, 44, 42),
        "wiki_logo": "World_Rally_Championship",
    },
}

CACHE_LOGOS = {}


def obter_eventos_motorizados_hoje():
    agora_utc = datetime.now(timezone.utc)
    hoje_str = agora_utc.strftime("%Y-%m-%d")
    ano_atual = str(agora_utc.year)
    print(f"Data UTC no servidor: {hoje_str} (Epoca {ano_atual})")

    eventos_hoje = []
    vistos = set()

    for league_id, info in CAMPEONATOS_MOTORIZADOS.items():
        # Consulta a epoca completa e os proximos eventos da liga
        urls = [
            f"https://www.thesportsdb.com/api/v1/json/3/eventsseason.php?id={league_id}&s={ano_atual}",
            f"https://www.thesportsdb.com/api/v1/json/3/eventsnextleague.php?id={league_id}",
        ]

        for url in urls:
            try:
                resp = requests.get(url, timeout=15)
                if resp.status_code != 200:
                    continue

                lista = resp.json().get("events") or []
                for ev in lista:
                    ev_id = ev.get("idEvent")
                    if not ev_id or ev_id in vistos:
                        continue

                    data_ev = (ev.get("dateEvent") or "").strip()
                    data_fim = (ev.get("dateEventLocal") or data_ev).strip()

                    # Verifica se o evento decorre hoje
                    if data_ev == hoje_str or data_fim == hoje_str:
                        vistos.add(ev_id)
                        hora_raw = (ev.get("strTime") or "00:00:00").strip()
                        hora_fmt = hora_raw[:5].replace(":", "H") if len(hora_raw) >= 5 and hora_raw[:5] != "00:00" else "DIA TODO"

                        eventos_hoje.append({
                            "id": ev_id,
                            "campeonato": info["nome"],
                            "cor_destaque": info["cor_destaque"],
                            "cor_fundo_1": info["cor_fundo_1"],
                            "cor_fundo_2": info["cor_fundo_2"],
                            "wiki_logo": info["wiki_logo"],
                            "evento": ev.get("strEvent") or "Grande Prémio",
                            "circuito": ev.get("strVenue") or ev.get("strCountry") or "",
                            "pais": ev.get("strCountry") or "",
                            "hora": hora_fmt,
                            "thumb": ev.get("strThumb") or ev.get("strPoster"),
                        })
            except Exception as e:
                print(f"Aviso ao consultar {info['nome']}: {e}")

    print(f"Total de eventos motorizados hoje: {len(eventos_hoje)}")
    return eventos_hoje


def descarregar_logo_campeonato(wiki_titulo):
    if wiki_titulo in CACHE_LOGOS:
        return CACHE_LOGOS[wiki_titulo].copy()

    headers = {
        "User-Agent": "BotDesportoCartazes/1.0 (https://sembloqueios.com; contato@sembloqueios.com)"
    }
    try:
        url_summary = f"https://en.wikipedia.org/api/rest_v1/page/summary/{wiki_titulo}"
        resp = requests.get(url_summary, headers=headers, timeout=10)
        if resp.status_code == 200:
            dados = resp.json()
            img_url = dados.get("originalimage", {}).get("source") or dados.get("thumbnail", {}).get("source")
            if img_url:
                r_img = requests.get(img_url, headers=headers, timeout=12)
                if r_img.status_code == 200:
                    conteudo = r_img.content
                    if img_url.lower().endswith(".svg") or b"<svg" in conteudo[:300].lower():
                        conteudo = cairosvg.svg2png(bytestring=conteudo, output_width=360, output_height=180)
                    img = Image.open(BytesIO(conteudo)).convert("RGBA")
                    img.thumbnail((360, 180), Image.Resampling.LANCZOS)
                    CACHE_LOGOS[wiki_titulo] = img
                    return img.copy()
    except Exception as e:
        print(f"Aviso logo {wiki_titulo}: {e}")

    vazio = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    CACHE_LOGOS[wiki_titulo] = vazio
    return vazio


def obter_fonte_ajustada(draw, texto, largura_max=920, tamanho_inicial=54):
    tamanho = tamanho_inicial
    while tamanho >= 26:
        try:
            fonte = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", tamanho)
        except Exception:
            return ImageFont.load_default()
        bbox = draw.textbbox((0, 0), texto, font=fonte)
        if (bbox[2] - bbox[0]) <= largura_max:
            return fonte
        tamanho -= 2
    return fonte


def criar_cartaz_motorizado(ev):
    largura, altura = 1080, 1080
    cartaz = Image.new("RGBA", (largura, altura), (*ev["cor_fundo_1"], 255))
    draw = ImageDraw.Draw(cartaz)

    c1 = ev["cor_fundo_1"]
    c2 = ev["cor_fundo_2"]
    for y in range(altura):
        r = int(c1[0] + (y / altura) * (c2[0] - c1[0]))
        g = int(c1[1] + (y / altura) * (c2[1] - c1[1]))
        b = int(c1[2] + (y / altura) * (c2[2] - c1[2]))
        draw.line([(0, y), (largura, y)], fill=(r, g, b, 255))

    # Barra superior com a cor oficial da categoria
    draw.rectangle([0, 0, largura, 18], fill=ev["cor_destaque"])

    try:
        fonte_topo = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
        fonte_media = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
        fonte_pequena = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30)
    except Exception:
        fonte_topo = fonte_media = fonte_pequena = ImageFont.load_default()

    # Logotipo da F1 / MotoGP / WRC no topo
    logo = descarregar_logo_campeonato(ev["wiki_logo"])
    if logo.width > 20:
        # Caixa branca suave atras do logo para garantir contraste
        box_w, box_h = logo.width + 60, logo.height + 36
        x0 = (largura - box_w) // 2
        y0 = 95
        draw.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=24, fill=(245, 247, 250))
        cartaz.paste(logo, ((largura - logo.width) // 2, y0 + 18), logo)
        y_categoria = y0 + box_h + 55
    else:
        y_categoria = 180

    # Nome da categoria
    draw.text((largura / 2, y_categoria), ev["campeonato"], font=fonte_topo, fill=ev["cor_destaque"], anchor="mm")

    # Linha divisoria
    draw.line([(240, y_categoria + 45), (840, y_categoria + 45)], fill=(255, 255, 255, 60), width=3)

    # Nome do Grande Premio / Rali
    titulo_gp = ev["evento"].upper()
    fonte_gp = obter_fonte_ajustada(draw, titulo_gp, largura_max=940, tamanho_inicial=54)
    draw.text((largura / 2, 520), titulo_gp, font=fonte_gp, fill=(255, 255, 255), anchor="mm")

    # Circuito / Pais
    local_txt = ev["circuito"]
    if ev["pais"] and ev["pais"].lower() not in local_txt.lower():
        local_txt = f"{local_txt} • {ev['pais']}" if local_txt else ev["pais"]
    if local_txt:
        fonte_local = obter_fonte_ajustada(draw, local_txt.upper(), largura_max=900, tamanho_inicial=34)
        draw.text((largura / 2, 610), local_txt.upper(), font=fonte_local, fill=(200, 210, 225), anchor="mm")

    # Caixa de horario
    texto_hora = f"HOJE • {ev['hora']} (UTC)" if ev["hora"] != "DIA TODO" else "HOJE • EM PISTA"
    draw.rounded_rectangle([270, 740, 810, 835], radius=22, fill=ev["cor_destaque"])
    cor_texto_hora = (12, 18, 32) if ev["campeonato"] != "FORMULA 1" else (255, 255, 255)
    draw.text((largura / 2, 787), texto_hora, font=fonte_media, fill=cor_texto_hora, anchor="mm")

    # Rodape
    draw.text((largura / 2, 1005), "sembloqueios.com", font=fonte_pequena, fill=(180, 190, 210), anchor="mm")

    caminho_img = f"motor_{ev['id']}.png"
    cartaz.convert("RGB").save(caminho_img, "PNG")
    return caminho_img


def enviar_telegram(caminho_img, ev):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    local_str = f"📍 {ev['circuito']}\n" if ev["circuito"] else ""
    hora_str = f"{ev['hora']} (UTC)" if ev["hora"] != "DIA TODO" else "Durante o dia"

    legenda = (
        f"🏎️ DESPORTO MOTORIZADO • {ev['campeonato']}\n\n"
        f"🏁 {ev['evento']}\n"
        f"{local_str}"
        f"⏰ Horário: {hora_str}\n\n"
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
    eventos = obter_eventos_motorizados_hoje()
    if not eventos:
        print("Nenhuma corrida de F1, MotoGP ou WRC agendada para hoje.")
    for ev in eventos:
        img = criar_cartaz_motorizado(ev)
        sucesso = enviar_telegram(img, ev)
        if os.path.exists(img):
            os.remove(img)
        if sucesso:
            print(f"Publicado: [{ev['campeonato']}] {ev['evento']}")
        else:
            print(f"Falhou envio: {ev['evento']}")
        time.sleep(1.5)
