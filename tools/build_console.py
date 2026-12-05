"""Pack the compiled core and catalogue into one fully offline document."""
import base64,json
from pathlib import Path
w=Path(__file__).resolve().parents[1]
html=(w/'console/template.html').read_text()
catalog=json.loads((w/'simulator/catalog.json').read_text())
(w/'console/index.html').write_text(html.replace('__WASM__',base64.b64encode((w/'console/model.wasm').read_bytes()).decode()).replace('__CATALOG__',json.dumps(catalog,separators=(',',':'))))
