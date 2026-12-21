"""Redes sociais declaradas ao TSE pelos candidatos que têm ficha no programa.

Lê os arquivos oficiais "rede_social_candidato" de 2026 e 2024 na base da Central de Inteligência Eleitoral
(só leitura), fica apenas com as candidaturas presentes nos blocos dados-parl e dados-eleitos do index.html
e grava o bloco JSON dados-redes logo depois de dados-eleitos.

Uso: python rotina/gerar_redes.py [caminho do index.html]
"""
import csv, io, json, re, sys, zipfile
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

BASE = Path(r'D:\Macros\CIE\data\raw\tse\candidatos')
FONTES = [BASE / '2026' / 'rede_social_candidato_2026_BRASIL.csv', BASE / '2024' / 'rede_social_candidato_2024.zip']
INDEX = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'index.html'

REDES = [  # (chave, nome, trechos do domínio)
    ('instagram', 'Instagram', ('instagram.com', 'instagr.am')),
    ('facebook', 'Facebook', ('facebook.com', 'fb.com', 'fb.me', 'm.facebook.com')),
    ('x', 'X', ('twitter.com', 'x.com')),
    ('tiktok', 'TikTok', ('tiktok.com',)),
    ('youtube', 'YouTube', ('youtube.com', 'youtu.be')),
    ('threads', 'Threads', ('threads.net', 'threads.com')),
    ('linkedin', 'LinkedIn', ('linkedin.com',)),
    ('kwai', 'Kwai', ('kwai.com', 'kw.ai')),
    ('whatsapp', 'WhatsApp', ('wa.me', 'whatsapp.com')),
    ('telegram', 'Telegram', ('t.me', 'telegram.me')),
]
FORA = {'whatsapp', 'telegram'}   # links com telefone ou grupo: ficam fora do repositório público
POR_REDE = 2                      # no máximo 2 links de cada rede por candidatura
ORDEM = [r[0] for r in REDES] + ['site']
SEM_CAIXA = {'instagram', 'x', 'tiktok', 'threads', 'kwai'}   # nomes de usuário sem diferença de maiúsculas


def classificar(host):
    host = host.lower().removeprefix('www.')
    for k, _, doms in REDES:
        if any(host == d or host.endswith('.' + d) for d in doms):
            return k
    return 'site'


def normalizar(bruto):
    u = (bruto or '').strip().strip('"\'').replace(' ', '')
    if not u or '@' in u.split('/')[0] and '.' in u.split('@')[-1] and '/' not in u:   # e-mail
        return None
    if u.startswith('@'):
        return None   # usuário sem rede: não dá para saber onde
    caixa_alta = not re.search(r'[a-z]', u)   # o TSE gravou alguns endereços inteiros em maiúsculas
    if caixa_alta:
        u = u.lower()
    if not re.match(r'^https?://', u, re.I):
        u = 'https://' + u.lstrip('/')
    try:
        s = urlsplit(u)
    except ValueError:
        return None
    host = (s.hostname or '').lower()
    if '.' not in host or len(host) < 4:
        return None
    rede = classificar(host)
    if rede in FORA:
        return None
    path = s.path.rstrip('/')
    if rede in SEM_CAIXA:
        path = path.lower()
    if caixa_alta and rede == 'facebook' and re.match(r'/(share|p|reel|story)', path):
        return None   # código de compartilhamento depende de maiúsculas: em caixa alta não abre
    if not path and rede != 'site':
        return None   # só o domínio da rede, sem perfil
    # parâmetros de rastreio saem; ficam só os que identificam o perfil ou o vídeo
    keep = [q for q in s.query.split('&') if q.split('=')[0].lower() in ('id', 'v')] if s.query else []
    query = '?' + '&'.join(keep) if keep and rede in ('facebook', 'youtube') else ''
    return rede, f'https://{host.removeprefix("www.") if rede != "site" else host}{path}{query}'


def usuario(rede, url):
    p = [x for x in urlsplit(url).path.split('/') if x]
    if rede == 'kwai':
        h = next((x for x in p if '@' in x), '')
        return '@' + h.split('@')[-1] if h else ''
    if rede in ('instagram', 'x', 'threads') and p:
        return '@' + p[0].lstrip('@')
    if rede == 'tiktok' and p and p[0].startswith('@'):
        return p[0]
    if rede == 'youtube' and p and p[0].startswith('@'):
        return p[0]
    if rede == 'facebook' and p and p[0].lower() not in ('share', 'profile.php', 'people', 'pages', 'groups', 'p', 'reel', 'watch'):
        return p[0]
    if rede == 'site':
        return urlsplit(url).hostname.removeprefix('www.')
    return ''


def linhas():
    for f in FONTES:
        if f.suffix == '.zip':
            with zipfile.ZipFile(f) as z:
                for n in z.namelist():
                    if n.lower().endswith('.csv'):
                        with z.open(n) as h:
                            yield from csv.DictReader(io.TextIOWrapper(h, encoding='latin1'), delimiter=';')
        else:
            with open(f, encoding='latin1', newline='') as h:
                yield from csv.DictReader(h, delimiter=';')


def main():
    html = INDEX.read_text(encoding='utf8')
    sqs = set()
    for bid in ('dados-parl', 'dados-eleitos'):
        m = re.search(r'<script type="application/json" id="%s">(.*?)</script>' % bid, html, re.S)
        sqs |= {str(p['sq']) for p in json.loads(m.group(1))['pessoas']}
    redes = {}
    for r in linhas():
        sq = str(r.get('SQ_CANDIDATO', '')).strip()
        if sq not in sqs:
            continue
        n = normalizar(r.get('DS_URL'))
        if not n:
            continue
        rede, url = n
        L = redes.setdefault(sq, [])
        if all(url.lower() != u.lower() for _, u, _ in L) and sum(1 for k, _, _ in L if k == rede) < POR_REDE:
            L.append((rede, url, usuario(rede, url)))
    out = {sq: [[k, u, h] for k, u, h in sorted(L, key=lambda x: ORDEM.index(x[0]))] for sq, L in redes.items()}
    bloco = json.dumps({'geradoEm': date.today().isoformat(), 'fonte': 'TSE: redes sociais declaradas no registro de candidatura (2024 e 2026); sem links de WhatsApp e Telegram', 'redes': out}, ensure_ascii=False, separators=(',', ':'))
    tag = f'<script type="application/json" id="dados-redes">{bloco}</script>'
    if 'id="dados-redes"' in html:
        html = re.sub(r'<script type="application/json" id="dados-redes">.*?</script>', lambda _: tag, html, count=1, flags=re.S)
    else:
        m = re.search(r'(<script type="application/json" id="dados-eleitos">.*?</script>)', html, re.S)
        html = html[:m.end()] + '\n' + tag + html[m.end():]
    INDEX.write_text(html, encoding='utf8', newline='')
    com = len(out)
    print(f'{com} de {len(sqs)} candidaturas com rede social; {sum(len(v) for v in out.values())} links; bloco de {len(tag) // 1024} KB')


if __name__ == '__main__':
    main()
