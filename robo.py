import os
import time
import threading
from datetime import datetime
from flask import Flask
import ccxt
import pandas as pd
import requests

app = Flask(__name__)

@app.route('/')
def status():
    return "Robo OKX 5x (Top 34 + ADX>=25 + EMA200) ATIVO 24/7!"

API_KEY_OKX = 'fc2d0f85-b8e4-4c1f-a33b-2bc0283b2655'
SECRET_KEY_OKX = 'B404E0CA7C6B59A11ABF7A2D17115157'
PASSPHRASE_OKX = 'Helinaemariaedom04@'

CANAL_NTFY = "jonas_okx_sinais_1988"

# Lista refinada com 34 ativos (IMX removida por anomalia de stop)
LISTA_ATIVOS = [
    'BTC/USDT:USDT', 'ETH/USDT:USDT', 'SOL/USDT:USDT', 'DOGE/USDT:USDT', 'XRP/USDT:USDT',
    'LINK/USDT:USDT', 'BNB/USDT:USDT', 'AVAX/USDT:USDT', 'ATOM/USDT:USDT', 'DOT/USDT:USDT',
    'TRX/USDT:USDT', 'BCH/USDT:USDT', 'SAND/USDT:USDT', 'SUI/USDT:USDT', 'AAVE/USDT:USDT',
    'INJ/USDT:USDT', 'ORDI/USDT:USDT', 'SUSHI/USDT:USDT', 'UNI/USDT:USDT', 'ETHFI/USDT:USDT',
    'ETC/USDT:USDT', 'HBAR/USDT:USDT', 'WIF/USDT:USDT', 'COMP/USDT:USDT', 'STRK/USDT:USDT',
    'ADA/USDT:USDT', 'LDO/USDT:USDT', 'AR/USDT:USDT', 'RENDER/USDT:USDT', 'ARB/USDT:USDT',
    'SEI/USDT:USDT', 'THETA/USDT:USDT', 'FIL/USDT:USDT', 'PENDLE/USDT:USDT'
]

TIMEFRAME_SINAL = '30m'
VALOR_POR_ORDEM_USDT = 50.0
ALAVANCAGEM = 5
MAX_POSICOES_SIMULTANEAS = 3
COOLDOWN_MOEDA_SEGUNDOS = 14400
INTERVALO_GLOBAL_ORDENS = 900
ADX_MINIMO = 25.0                 # Exige tendencia forte confirmada

historico_entradas = {}
ultima_ordem_global = 0
trades_notificados = set()

provedor_dados = ccxt.bybit({'enableRateLimit': True, 'options': {'defaultType': 'linear'}})
okx_corretora = ccxt.okx({
    'apiKey': API_KEY_OKX.strip(),
    'secret': SECRET_KEY_OKX.strip(),
    'password': PASSPHRASE_OKX.strip(),
    'enableRateLimit': True,
    'options': {'defaultType': 'swap', 'adjustForTimeDifference': True}
})
okx_corretora.set_sandbox_mode(True)

def avisar_celular(mensagem, titulo="Robo OKX Render 5x"):
    print(f"[RENDER]: {mensagem}", flush=True)
    try:
        url_ntfy = "https:" + chr(47) + chr(47) + "ntfy.sh" + chr(47) + CANAL_NTFY
        requests.post(
            url_ntfy,
            data=mensagem.replace('*', '').encode('utf-8'),
            headers={"Title": titulo.encode('utf-8'), "Priority": "4"},
            timeout=10
        )
    except Exception as e:
        print(f"Erro ntfy: {e}", flush=True)

def inicializar_historico_fechado():
      avisar_celular("Blindagem ADX>=25 + EMA200 ATIVADA no Render 24/7!", titulo="Estrategia Blindada")
    while True:
        verificar_trades_fechados()
        bussola_atual = obter_tendencia_btc()
        print(f"[{time.strftime('%H:%M:%S')}] Varredura Top 34 (ADX>=25) | BTC: {bussola_atual}", flush=True)
        for ativo in LISTA_ATIVOS:
            processar_estrategia(ativo, bussola_atual)
            time.sleep(0.1)
        time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=loop_robo, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

