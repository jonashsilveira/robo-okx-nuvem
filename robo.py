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
ADX_MINIMO = 25.0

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
    try:
        historico = okx_corretora.fetch_positions_history(limit=15)
        for h in historico:
            trades_notificados.add(f"{h['symbol']}_{h['lastUpdateTimestamp']}")
    except Exception:
        pass

def verificar_trades_fechados():
    try:
        historico = okx_corretora.fetch_positions_history(limit=5)
        for h in historico:
            id_trade = f"{h['symbol']}_{h['lastUpdateTimestamp']}"
            if id_trade not in trades_notificados:
                trades_notificados.add(id_trade)
                pnl = float(h.get('realizedPnl', 0))
                saldo = okx_corretora.fetch_balance()['USDT']['total']
                status_txt = "LUCRO REALIZADO (TAKE PROFIT)" if pnl > 0 else "STOP ACIONADO (STOP LOSS)"
                resumo = (
                    f"{status_txt}\n"
                    f"- Ativo: {h['symbol']}\n"
                    f"- Resultado: {pnl:+.2f} USDT\n"
                    f"- Saldo Atual Demo: {saldo:.2f} USDT"
                )
                avisar_celular(resumo, titulo="Resumo Trade Fechado")
    except Exception:
        pass

def buscar_dados(simbolo, timeframe):
    try:
        ohlv = provedor_dados.fetch_ohlcv(simbolo.replace('/USDT:USDT', 'USDT'), timeframe=timeframe, limit=220, params={'category': 'linear'})
        if ohlv:
            return pd.DataFrame(ohlv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        return None
    except Exception:
        return None

def calcular_indicadores(df):
    df['sma_9'] = df['close'].rolling(window=9).mean()
    df['sma_21'] = df['close'].rolling(window=21).mean()
    df['ema_50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['ema_200'] = df['close'].ewm(span=200, adjust=False).mean()
    high_low = df['high'] - df['low']
    high_cp = (df['high'] - df['close'].shift()).abs()
    low_cp = (df['low'] - df['close'].shift()).abs()
    tr = pd.concat([high_low, high_cp, low_cp], axis=1).max(axis=1)
    df['atr'] = tr.rolling(window=14).mean()
    up_move = df['high'] - df['high'].shift()
    down_move = df['low'].shift() - df['low']
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    atr_smooth = tr.ewm(alpha=1/14, adjust=False).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/14, adjust=False).mean() / atr_smooth)
    minus_di = 100 * (minus_dm.ewm(alpha=1/14, adjust=False).mean() / atr_smooth)
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    df['adx'] = dx.ewm(alpha=1/14, adjust=False).mean()
    return df


def obter_tendencia_btc():
    df_btc = buscar_dados('BTC/USDT:USDT', TIMEFRAME_SINAL)
    if df_btc is None or len(df_btc) < 205:
        return 'NEUTRO'
    df_btc = calcular_indicadores(df_btc)
    atual = df_btc.iloc[-1]
    if atual['close'] > atual['ema_50'] and atual['close'] > atual['ema_200']:
        return 'LONG'
    elif atual['close'] < atual['ema_50'] and atual['close'] < atual['ema_200']:
        return 'SHORT'
    return 'NEUTRO'

def obter_posicoes_ativas():
    try:
        posicoes = okx_corretora.fetch_positions()
        return [p['symbol'] for p in posicoes if float(p.get('contracts', 0)) > 0]
    except Exception:
        return []

def janela_fechamento_vela_30m():
    minuto_atual = datetime.now().minute
    return (27 <= minuto_atual <= 29) or (57 <= minuto_atual <= 59)

def executar_ordem_okx(direcao, simbolo, preco_atual, atr_valor):
    global ultima_ordem_global
    try:
        if (time.time() - ultima_ordem_global) < INTERVALO_GLOBAL_ORDENS:
            return
        ativas = obter_posicoes_ativas()
        if simbolo in ativas or len(ativas) >= MAX_POSICOES_SIMULTANEAS:
            return

        mercados = okx_corretora.load_markets()
        tamanho_contrato = mercados[simbolo].get('contractSize', 1)
        okx_corretora.set_leverage(ALAVANCAGEM, simbolo, params={'mgnMode': 'isolated'})
        valor_posicao = VALOR_POR_ORDEM_USDT * ALAVANCAGEM
        qtd = okx_corretora.amount_to_precision(simbolo, valor_posicao / (preco_atual * tamanho_contrato))
        if float(qtd) <= 0:
            return

        if direcao == 'LONG':
            stop = preco_atual - (atr_valor * 1.6)
            take = preco_atual + (atr_valor * 3.0)
            params_okx = {
                'tdMode': 'isolated',
                'attachAlgoOrds': [{
                    'tpTriggerPx': okx_corretora.price_to_precision(simbolo, take),
                    'tpOrdPx': '-1',
                    'slTriggerPx': okx_corretora.price_to_precision(simbolo, stop),
                    'slOrdPx': '-1'
                }]
            }
            okx_corretora.create_market_buy_order(simbolo, qtd, params=params_okx)
            ultima_ordem_global = time.time()
            historico_entradas[simbolo] = time.time()
            avisar_celular(f"COMPRA 5X (ADX>=25 + EMA200): {simbolo}\n- Entrada: ${preco_atual:.4f}\n- Alvo (TP 3.0x): ${take:.4f}\n- Stop (SL): ${stop:.4f}", titulo="Nova Ordem Aberta")
            
        elif direcao == 'SHORT':
            stop = preco_atual + (atr_valor * 1.6)
            take = preco_atual - (atr_valor * 3.0)
            params_okx = {
                'tdMode': 'isolated',
                'attachAlgoOrds': [{
                    'tpTriggerPx': okx_corretora.price_to_precision(simbolo, take),
                    'tpOrdPx': '-1',
                    'slTriggerPx': okx_corretora.price_to_precision(simbolo, stop),
                    'slOrdPx': '-1'
                }]
            }
            okx_corretora.create_market_sell_order(simbolo, qtd, params=params_okx)
            ultima_ordem_global = time.time()
            historico_entradas[simbolo] = time.time()
            avisar_celular(f"VENDA 5X (ADX>=25 + EMA200): {simbolo}\n- Entrada: ${preco_atual:.4f}\n- Alvo (TP 3.0x): ${take:.4f}\n- Stop (SL): ${stop:.4f}", titulo="Nova Ordem Aberta")
    except Exception as e:
        avisar_celular(f"FALHA NA OKX ({simbolo}): {str(e)}", titulo="Erro na Corretora")

def processar_estrategia(simbolo, bussola_btc):
    if (time.time() - historico_entradas.get(simbolo, 0)) < COOLDOWN_MOEDA_SEGUNDOS:
        return
    df_sinal = buscar_dados(simbolo, TIMEFRAME_SINAL)
    if df_sinal is None or len(df_sinal) < 205:
        return
    df_sinal = calcular_indicadores(df_sinal)
    c_anterior = df_sinal.iloc[-2]
    c_atual = df_sinal.iloc[-1]
    
    tem_forca = c_atual['adx'] >= ADX_MINIMO
    dentro_da_zona = (abs(c_atual['close'] - c_atual['sma_21']) / c_atual['sma_21']) <= 0.012
    tendencia_alta = (c_atual['close'] > c_atual['ema_50']) and (c_atual['close'] > c_atual['ema_200'])
    tendencia_baixa = (c_atual['close'] < c_atual['ema_50']) and (c_atual['close'] < c_atual['ema_200'])
    cruzou_long = (c_anterior['sma_9'] <= c_anterior['sma_21']) and (c_atual['sma_9'] > c_atual['sma_21'])
    cruzou_short = (c_anterior['sma_9'] >= c_anterior['sma_21']) and (c_atual['sma_9'] < c_atual['sma_21'])
    pode_disparar = janela_fechamento_vela_30m()

    if tem_forca and cruzou_long and dentro_da_zona and tendencia_alta and (bussola_btc == 'LONG') and pode_disparar:
        executar_ordem_okx('LONG', simbolo, c_atual['close'], c_atual['atr'])
    elif tem_forca and cruzou_short and dentro_da_zona and tendencia_baixa and (bussola_btc == 'SHORT') and pode_disparar:
        executar_ordem_okx('SHORT', simbolo, c_atual['close'], c_atual['atr'])

def loop_robo():
    print("ROBO OKX 5X + TOP 34 + ADX>=25 + EMA200 INICIADO NO RENDER.", flush=True)
    inicializar_historico_fechado()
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
