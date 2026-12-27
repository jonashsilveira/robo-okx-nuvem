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
