"""Contato oficial do gabinete (e-mail, telefone e endereço) de quem está em exercício na Câmara ou no Senado.

Fontes: API de dados abertos da Câmara (deputados em exercício, ultimoStatus.gabinete) e do Senado
(senadores em exercício, e-mail, telefones e endereço). Só dados institucionais publicados pelas casas.
Grava o bloco JSON dados-contatos logo depois de dados-redes (ou de dados-eleitos).

Quem foi eleito em 2026 sem mandato atual só ganha gabinete depois da posse (1º/2/2027): rode de novo depois dela.
Uso: python rotina/gerar_contatos.py [caminho do index.html]
"""
import json, re, sys, time, urllib.request
from datetime import date
from pathlib import Path

INDEX = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'index.html'
UA = {'Accept': 'application/json', 'User-Agent': 'gestao-de-mandato/1.0'}


def get(url, tent=3):
    for i in range(tent):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return json.loads(r.read().decode('utf8'))
        except Exception:
            if i == tent - 1:
                raise
            time.sleep(2 * (i + 1))


def fone(n):
    d = re.sub(r'\D', '', n or '')
    if len(d) == 8:
        return f'(61) {d[:4]}-{d[4:]}'
    if len(d) == 10:
        return f'({d[:2]}) {d[2:6]}-{d[6:]}'
    return n or ''


def camara(ids):
    em = {str(x['id']) for x in get('https://dadosabertos.camara.leg.br/api/v2/deputados?itens=1000')['dados']}
    out = {}
    for i in sorted(ids & em):
        g = get(f'https://dadosabertos.camara.leg.br/api/v2/deputados/{i}')['dados']['ultimoStatus']
        gb = g.get('gabinete') or {}
        end = ', '.join(x for x in [f"Anexo {gb['predio']}" if gb.get('predio') else '', f"{gb['andar']}º andar" if gb.get('andar') else '', f"gabinete {gb['sala']}" if gb.get('sala') else ''] if x)
        out[i] = {'casa': 'Câmara dos Deputados', 'email': gb.get('email') or g.get('email') or '', 'fones': [fone(gb.get('telefone'))] if gb.get('telefone') else [], 'end': end}
        time.sleep(.15)
    return out


def senado(ids):
    L = get('https://legis.senado.leg.br/dadosabertos/senador/lista/atual.json')['ListaParlamentarEmExercicio']['Parlamentares']['Parlamentar']
    em = {str(p['IdentificacaoParlamentar']['CodigoParlamentar']) for p in L}
    out = {}
    for i in sorted(ids & em):
        p = get(f'https://legis.senado.leg.br/dadosabertos/senador/{i}.json')['DetalheParlamentar']['Parlamentar']
        tel = (p.get('Telefones') or {}).get('Telefone') or []
        tel = tel if isinstance(tel, list) else [tel]
        end = re.sub(r'\s+', ' ', ((p.get('DadosBasicosParlamentar') or {}).get('EnderecoParlamentar') or '')).strip()
        out[i] = {'casa': 'Senado Federal', 'email': p['IdentificacaoParlamentar'].get('EmailParlamentar') or '',
                  'fones': [fone(t['NumeroTelefone']) for t in tel if t.get('IndicadorFax') != 'Sim' and t.get('NumeroTelefone')][:2], 'end': end}
        time.sleep(.15)
    return out


def main():
    html = INDEX.read_text(encoding='utf8')
    P = json.loads(re.search(r'<script type="application/json" id="dados-parl">(.*?)</script>', html, re.S).group(1))['pessoas']
    cam = {str(p['camara']['id']): p['sq'] for p in P if p.get('camara') and p['camara'].get('id')}
    sen = {str(p['senado']['id']): p['sq'] for p in P if p.get('senado') and p['senado'].get('id')}
    C, S = camara(set(cam)), senado(set(sen))
    out = {}
    for i, x in C.items():
        out.setdefault(cam[i], []).append(x)
    for i, x in S.items():
        out.setdefault(sen[i], []).append(x)
    bloco = json.dumps({'geradoEm': date.today().isoformat(), 'fonte': 'Câmara dos Deputados e Senado Federal, dados abertos: gabinete de quem está em exercício', 'contatos': out}, ensure_ascii=False, separators=(',', ':'))
    tag = f'<script type="application/json" id="dados-contatos">{bloco}</script>'
    if 'id="dados-contatos"' in html:
        html = re.sub(r'<script type="application/json" id="dados-contatos">.*?</script>', lambda _: tag, html, count=1, flags=re.S)
    else:
        m = re.search(r'(<script type="application/json" id="dados-redes">.*?</script>)', html, re.S) or re.search(r'(<script type="application/json" id="dados-eleitos">.*?</script>)', html, re.S)
        html = html[:m.end()] + '\n' + tag + html[m.end():]
    INDEX.write_text(html, encoding='utf8', newline='')
    print(f'{len(C)} deputados e {len(S)} senadores em exercício com contato ({len(cam)} com passagem pela Câmara, {len(sen)} pelo Senado)')


if __name__ == '__main__':
    main()
