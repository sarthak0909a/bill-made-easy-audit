"""Local review UI and functional photo importer; Google writes use apps-script/."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file, send_from_directory

from audit import calculate, tracker
from importer import Ledger
from tools.build_deliverables import make_workbook

ROOT = Path(__file__).resolve().parent


def create_app(db_path=None, demo=False):
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 10_000_000
    ledger = Ledger(db_path or ROOT / "ledger.sqlite3", demo=demo)
    app.config['LEDGER'] = ledger

    @app.before_request
    def local_only():
        # No cross-site form uploads or DNS-rebinding access to the local API.
        if request.host.split(':')[0] not in ('127.0.0.1','localhost'):
            return jsonify(error='Local access only'),403
        if request.method == 'POST' and request.headers.get('Origin') not in (None,request.host_url.rstrip('/')):
            return jsonify(error='Cross-origin request blocked'),403

    @app.get('/')
    def index():
        return render_template('index.html')

    @app.get('/api/state')
    def state():
        state = ledger.state()
        state['prices'] = tracker(state['invoices'])
        state['findings'] = json.loads((ROOT / 'data/findings.json').read_text(encoding='utf-8'))
        state['items'] = [{**item, 'supplier':inv['supplier'],'bill':inv['bill'],'invoice_no':inv['invoice_no']} for inv in state['invoices'] for item in calculate(inv)['items']]
        return jsonify(state)

    @app.post('/api/upload')
    def upload():
        file=request.files.get('photo')
        if not file:
            raise ValueError('Choose a bill photo')
        return jsonify(ledger.upload(file.read(),file.mimetype))

    @app.post('/api/approve')
    def approve():
        payload=request.get_json()
        return jsonify(ledger.approve(payload['hash'],payload['invoice'],payload['note']))

    @app.get('/api/export')
    def export():
        invoices=ledger.state()['invoices']
        manifest=json.loads((ROOT / 'data/manifest.json').read_text(encoding='utf-8'))
        findings=json.loads((ROOT / 'data/findings.json').read_text(encoding='utf-8'))
        workbook,_=make_workbook(invoices,manifest,findings)
        return send_file(BytesIO(workbook),download_name='Bills_Audit.xlsx',as_attachment=True,mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

    @app.get('/source/<path:name>')
    def source(name):
        return send_from_directory(ROOT / 'bills',name)

    @app.get('/api/source/<digest>')
    def uploaded_source(digest):
        with ledger.connect() as db:
            row=db.execute('SELECT content,mime FROM sources WHERE hash=?',(digest,)).fetchone()
        if not row:
            return jsonify(error='Source not found'),404
        return send_file(BytesIO(row['content']),mimetype=row['mime'])

    @app.errorhandler(ValueError)
    @app.errorhandler(KeyError)
    def bad_request(error):
        return jsonify(error=str(error)),400

    @app.errorhandler(413)
    def too_large(error):
        return jsonify(error='Image must be under 10 MB'),413

    return app


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--demo',action='store_true',help='Withhold bill 12 initially and enable labelled reviewed-source replay')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--db',default=None)
    args=parser.parse_args()
    create_app(args.db or ROOT / ('demo.sqlite3' if args.demo else 'ledger.sqlite3'),demo=args.demo).run(host='127.0.0.1',port=args.port,debug=False)
