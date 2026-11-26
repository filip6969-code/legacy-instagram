"""Crta storyje (stories.html) u headless Chromeu i sprema JPG-ove."""
import asyncio, base64, json, os
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))


async def _render(data, outdir):
    async with async_playwright() as p:
        args = ['--allow-file-access-from-files']
        if os.environ.get('HTTPS_PROXY'):
            args.append('--proxy-server=' + os.environ['HTTPS_PROXY'])
        exe = os.environ.get('CHROME_PATH') or None
        b = await p.chromium.launch(executable_path=exe, args=args)
        pg = await b.new_page()
        pg.on('console', lambda m: m.type == 'error' and print('  console:', m.text))
        await pg.add_init_script('window.DATA = ' + json.dumps(data, ensure_ascii=False) + ';')
        await pg.goto('file://' + os.path.join(HERE, 'stories.html'))
        res = await pg.evaluate('''async () => { const l = await window.__stories;
          return Promise.all(l.map(async o => { const b64 = await new Promise(r => { const fr = new FileReader();
            fr.onload = () => r(fr.result.split(',')[1]); fr.readAsDataURL(o.blob); });
            const { blob, ...meta } = o; return { ...meta, b64 }; })); }''')
        await b.close()
    os.makedirs(outdir, exist_ok=True)
    out = []
    for s in res:
        path = os.path.join(outdir, s['name'])
        with open(path, 'wb') as f:
            f.write(base64.b64decode(s.pop('b64')))
        s['path'] = path
        out.append(s)
    return out


def render(data, outdir):
    if not data['groups']:
        return []
    return asyncio.run(_render(data, outdir))
