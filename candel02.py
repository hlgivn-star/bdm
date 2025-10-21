import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import re

# Konfigurasi halaman dengan layout wide
st.set_page_config(
    page_title="Candle & Broker Analysis",
    page_icon="🕯️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Inisialisasi session state
if 'transaction_data' not in st.session_state:
    st.session_state.transaction_data = {}
if 'candle_data' not in st.session_state:
    st.session_state.candle_data = None
if 'selected_candle' not in st.session_state:
    st.session_state.selected_candle = None
if 'multi_day_df' not in st.session_state:
    st.session_state.multi_day_df = pd.DataFrame()
if 'chart_clicked' not in st.session_state:
    st.session_state.chart_clicked = None

# ===============================
# FUNGSI UPLOAD DAN PARSE DATA
# ===============================

def extract_date_from_filename(filename):
    """Ekstrak tanggal dari nama file"""
    filename = filename.lower()
    month_mapping = {
        'januari': '01', 'februari': '02', 'maret': '03', 'april': '04',
        'mei': '05', 'juni': '06', 'juli': '07', 'agustus': '08',
        'september': '09', 'oktober': '10', 'november': '11', 'desember': '12'
    }
    
    for month_name, month_num in month_mapping.items():
        pattern = f'(\d{{1,2}}){month_name}(\d{{4}})'
        match = re.search(pattern, filename)
        if match:
            day = match.group(1).zfill(2)
            year = match.group(2)
            return f"{year}-{month_num}-{day}"
    
    return None

def parse_transaction_data(file_content, filename, selected_date):
    """Parse data transaksi dari file teks"""
    lines = file_content.split('\n')
    brokers_data = {}
    
    # Ekstrak tanggal dari filename
    date_from_file = extract_date_from_filename(filename)
    if date_from_file:
        date_str = date_from_file
    elif selected_date:
        date_str = selected_date.strftime('%Y-%m-%d')
    else:
        date_str = datetime.now().strftime('%Y-%m-%d')
    
    for line in lines:
        if line.strip() == '':
            continue
            
        parts = line.split('\t')
        if len(parts) >= 9:
            try:
                buyer_code = parts[6].strip()
                seller_code = parts[7].strip()
                
                transaction = {
                    'date': date_str,
                    'time': parts[0].strip(),
                    'stock': parts[1].strip(),
                    'board': parts[2].strip(),
                    'price': int(parts[3].strip().replace(',', '')),
                    'quantity': int(parts[4].strip()),
                    'buyer_type': parts[5].strip(),
                    'buyer_code': buyer_code,
                    'seller_code': seller_code,
                    'seller_type': parts[8].strip()
                }
                
                # Proses untuk buyer
                if buyer_code not in brokers_data:
                    brokers_data[buyer_code] = []
                
                brokers_data[buyer_code].append({
                    **transaction,
                    'action': 'BUY',
                    'counterparty': seller_code,
                    'broker': buyer_code
                })
                
                # Proses untuk seller
                if seller_code not in brokers_data:
                    brokers_data[seller_code] = []
                
                brokers_data[seller_code].append({
                    **transaction,
                    'action': 'SELL', 
                    'counterparty': buyer_code,
                    'broker': seller_code
                })
                
            except (ValueError, IndexError) as e:
                continue
    
    return date_str, brokers_data

def reset_candle_data():
    """Reset data candle"""
    st.session_state.candle_data = None
    st.session_state.selected_candle = None
    st.session_state.multi_day_df = pd.DataFrame()
    st.session_state.chart_clicked = None

def aggregate_multi_day_data():
    """Mengumpulkan semua data transaksi dari semua hari ke dalam satu DataFrame"""
    all_transactions = []
    
    for date_str, brokers_data in st.session_state.transaction_data.items():
        for broker, transactions in brokers_data.items():
            for transaction in transactions:
                # Tambahkan field datetime untuk memudahkan processing
                transaction_with_datetime = transaction.copy()
                transaction_with_datetime['datetime'] = f"{transaction['date']} {transaction['time']}"
                all_transactions.append(transaction_with_datetime)
    
    if all_transactions:
        df = pd.DataFrame(all_transactions)
        # Konversi datetime string ke datetime object
        df['datetime'] = pd.to_datetime(df['datetime'], format='%Y-%m-%d %H:%M:%S')
        return df
    return pd.DataFrame()

def process_uploaded_files(uploaded_files, selected_date):
    """Proses file yang diupload"""
    # Reset candle data ketika ada file baru
    reset_candle_data()
    
    for uploaded_file in uploaded_files:
        try:
            content = uploaded_file.getvalue().decode('utf-8')
            filename = uploaded_file.name
            
            # Parse data
            date_str, brokers_data = parse_transaction_data(content, filename, selected_date)
            
            # Simpan ke session state
            if date_str not in st.session_state.transaction_data:
                st.session_state.transaction_data[date_str] = {}
            
            for broker, transactions in brokers_data.items():
                if broker in st.session_state.transaction_data[date_str]:
                    # Merge dengan data existing
                    st.session_state.transaction_data[date_str][broker].extend(transactions)
                else:
                    st.session_state.transaction_data[date_str][broker] = transactions
            
            st.success(f"✅ File {filename} berhasil diproses (Tanggal: {date_str})")
            
        except Exception as e:
            st.error(f"❌ Error processing {uploaded_file.name}: {str(e)}")
    
    # Setelah semua file diproses, buat multi-day dataframe
    if st.session_state.transaction_data:
        st.session_state.multi_day_df = aggregate_multi_day_data()
        st.success(f"📊 Data multi-hari berhasil dikumpulkan: {len(st.session_state.multi_day_df)} transaksi")

# ===============================
# FUNGSI ANALISIS CANDLE
# ===============================

def create_candle_from_multi_day_data(timeframe_minutes=15):
    """Buat data candle dari data multi-hari - VERSI OPTIMIZED"""
    try:
        if st.session_state.multi_day_df.empty:
            return None
        
        df = st.session_state.multi_day_df.copy()
        
        # Pastikan data terurut berdasarkan waktu
        df = df.sort_values('datetime')
        
        # PERBAIKAN: Ganti 'T' dengan 'min' untuk menghindari deprecation warning
        df['time_group'] = df['datetime'].dt.floor(f'{timeframe_minutes}min')
        
        # Buat data OHLC per interval
        ohlc_data = []
        detailed_activity = []
        
        for time_group, group in df.groupby('time_group'):
            if len(group) > 0:
                prices = group['price'].values
                volumes = group['quantity'].values
                
                ohlc = {
                    'timestamp': time_group,
                    'open': prices[0],
                    'high': np.max(prices),
                    'low': np.min(prices),
                    'close': prices[-1],
                    'volume': np.sum(volumes),
                    'transaction_count': len(group)
                }
                
                # Hitung aktivitas broker dalam candle ini
                broker_stats = {}
                for _, row in group.iterrows():
                    broker = row['broker']
                    if broker not in broker_stats:
                        broker_stats[broker] = {
                            'total_volume': 0,
                            'buy_volume': 0,
                            'sell_volume': 0,
                            'transactions': []
                        }
                    
                    broker_stats[broker]['total_volume'] += row['quantity']
                    if row['action'] == 'BUY':
                        broker_stats[broker]['buy_volume'] += row['quantity']
                    else:
                        broker_stats[broker]['sell_volume'] += row['quantity']
                    
                    broker_stats[broker]['transactions'].append({
                        'time': row['time'],
                        'action': row['action'],
                        'quantity': row['quantity'],
                        'price': row['price'],
                        'counterparty': row.get('counterparty', ''),
                        'stock': row['stock']
                    })
                
                ohlc_data.append(ohlc)
                detailed_activity.append({
                    'timestamp': time_group,
                    'broker_stats': broker_stats,
                    'all_transactions': group.to_dict('records')
                })
        
        # HAPUS PERHITUNGAN MA - SESUAI PERMINTAAN
        if len(ohlc_data) > 0:
            df_candles = pd.DataFrame(ohlc_data)
            # Convert back to list of dicts
            ohlc_data = df_candles.to_dict('records')
        
        return {
            'candles': ohlc_data,
            'detailed_activity': detailed_activity,
            'timeframe': f'{timeframe_minutes}M',
            'total_candles': len(ohlc_data),
            'total_transactions': len(df),
            'date_range': f"{df['datetime'].min().strftime('%Y-%m-%d')} to {df['datetime'].max().strftime('%Y-%m-%d')}"
        }
        
    except Exception as e:
        st.error(f"Error creating candle data: {str(e)}")
        return None

def create_interactive_candle_chart(candle_data, selected_candle=None):
    """Buat chart candle interaktif - TANPA INDIKATOR MA"""
    if not candle_data or not candle_data['candles']:
        return None
    
    candles = candle_data['candles']
    
    # Buat figure dengan 3 subplots
    fig = make_subplots(
        rows=3, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        subplot_titles=('Harga', 'Volume', 'Transaction Count'),
        row_heights=[0.6, 0.2, 0.2]
    )
    
    # Data untuk candlestick
    dates = [candle['timestamp'] for candle in candles]
    opens = [candle['open'] for candle in candles]
    highs = [candle['high'] for candle in candles]
    lows = [candle['low'] for candle in candles]
    closes = [candle['close'] for candle in candles]
    volumes = [candle['volume'] for candle in candles]
    transaction_counts = [candle['transaction_count'] for candle in candles]
    
    # Warna candle
    colors = ['red' if closes[i] < opens[i] else 'green' for i in range(len(candles))]
    
    # Tambahkan candlestick
    fig.add_trace(
        go.Candlestick(
            x=dates,
            open=opens,
            high=highs,
            low=lows,
            close=closes,
            name='OHLC'
        ),
        row=1, col=1
    )
    
    # HAPUS INDIKATOR MA - SESUAI PERMINTAAN
    
    # Highlight selected candle
    if selected_candle:
        selected_idx = None
        for i, candle in enumerate(candles):
            if candle['timestamp'] == selected_candle:
                selected_idx = i
                break
        
        if selected_idx is not None:
            fig.add_trace(
                go.Scatter(
                    x=[dates[selected_idx]],
                    y=[closes[selected_idx]],
                    mode='markers',
                    marker=dict(
                        color='yellow',
                        size=15,
                        symbol='star',
                        line=dict(color='black', width=2)
                    ),
                    name='Selected Candle'
                ),
                row=1, col=1
            )
    
    # Tambahkan volume bars
    fig.add_trace(
        go.Bar(
            x=dates,
            y=volumes,
            marker_color=colors,
            name='Volume',
            opacity=0.7
        ),
        row=2, col=1
    )
    
    # HAPUS VOLUME MA20 - SESUAI PERMINTAAN
    
    # Tambahkan transaction count
    fig.add_trace(
        go.Bar(
            x=dates,
            y=transaction_counts,
            marker_color='lightblue',
            name='Transaction Count',
            opacity=0.7
        ),
        row=3, col=1
    )
    
    fig.update_layout(
        title=f"Candle Chart {candle_data['timeframe']} - {candle_data['date_range']}",
        height=600,
        showlegend=True,
        xaxis_rangeslider_visible=False,
        hovermode='x unified'
    )
    
    fig.update_yaxes(title_text='Harga', row=1, col=1)
    fig.update_yaxes(title_text='Volume', row=2, col=1)
    fig.update_yaxes(title_text='Transactions', row=3, col=1)
    
    return fig

def show_candle_summary(candle_info, candle_data):
    """Tampilkan summary candle"""
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Open", f"{candle_info['open']:,}")
        st.metric("Price Change", f"{(candle_info['close'] - candle_info['open']):,}")
    with col2:
        st.metric("High", f"{candle_info['high']:,}")
        st.metric("High-Low Range", f"{(candle_info['high'] - candle_info['low']):,}")
    with col3:
        st.metric("Low", f"{candle_info['low']:,}")
        st.metric("Timeframe", candle_data['timeframe'])
    with col4:
        st.metric("Close", f"{candle_info['close']:,}")
        st.metric("Date Range", candle_data['date_range'])
    
    col5, col6, col7 = st.columns(3)
    with col5:
        st.metric("Volume Total", f"{candle_info['volume']:,} lot")
    with col6:
        st.metric("Jumlah Transaksi", candle_info['transaction_count'])
    with col7:
        avg_price = np.mean([candle_info['open'], candle_info['high'], candle_info['low'], candle_info['close']])
        st.metric("Harga Rata-rata", f"{avg_price:,.0f}")

def show_broker_activity_for_candle(broker_stats, candle_info):
    """Tampilkan aktivitas broker untuk candle tertentu"""
    # Siapkan data untuk tabel broker
    broker_data = []
    for broker, stats in broker_stats.items():
        total_vol = stats['total_volume']
        buy_vol = stats['buy_volume']
        sell_vol = stats['sell_volume']
        buy_ratio = (buy_vol / total_vol * 100) if total_vol > 0 else 0
        
        broker_data.append({
            'Broker': broker,
            'Total Volume': total_vol,
            'Buy Volume': buy_vol,
            'Sell Volume': sell_vol,
            'Buy Ratio %': f"{buy_ratio:.1f}%",
            'Jumlah Transaksi': len(stats['transactions'])
        })
    
    # Urutkan berdasarkan volume total
    broker_data.sort(key=lambda x: x['Total Volume'], reverse=True)
    
    # Tampilkan tabel broker
    broker_df = pd.DataFrame(broker_data)
    st.dataframe(broker_df, use_container_width=True, height=300)
    
    # Top 3 Broker Dominan untuk candle ini
    st.subheader("🏆 Top 3 Broker Dominan - Candle Ini")
    
    # Hitung total volume buy dan sell untuk persentase
    total_buy_volume = sum([broker['Buy Volume'] for broker in broker_data])
    total_sell_volume = sum([broker['Sell Volume'] for broker in broker_data])
    
    # Top 3 Buy Brokers
    top_buy_brokers = sorted(broker_data, key=lambda x: x['Buy Volume'], reverse=True)[:3]
    # Top 3 Sell Brokers  
    top_sell_brokers = sorted(broker_data, key=lambda x: x['Sell Volume'], reverse=True)[:3]
    
    col_buy, col_sell = st.columns(2)
    
    with col_buy:
        st.markdown("**🟢 Top 3 Buy Brokers:**")
        for i, broker in enumerate(top_buy_brokers, 1):
            percentage = (broker['Buy Volume'] / total_buy_volume * 100) if total_buy_volume > 0 else 0
            st.write(f"{i}. **{broker['Broker']}**: {broker['Buy Volume']:,} lot ({percentage:.1f}%)")
        
        if top_buy_brokers:
            dominant_buy = top_buy_brokers[0]
            dominant_buy_percentage = (dominant_buy['Buy Volume'] / total_buy_volume * 100) if total_buy_volume > 0 else 0
            st.success(f"**Buy Leader**: {dominant_buy['Broker']} - {dominant_buy['Buy Volume']:,} lot ({dominant_buy_percentage:.1f}%)")
    
    with col_sell:
        st.markdown("**🔴 Top 3 Sell Brokers:**")
        for i, broker in enumerate(top_sell_brokers, 1):
            percentage = (broker['Sell Volume'] / total_sell_volume * 100) if total_sell_volume > 0 else 0
            st.write(f"{i}. **{broker['Broker']}**: {broker['Sell Volume']:,} lot ({percentage:.1f}%)")
        
        if top_sell_brokers:
            dominant_sell = top_sell_brokers[0]
            dominant_sell_percentage = (dominant_sell['Sell Volume'] / total_sell_volume * 100) if total_sell_volume > 0 else 0
            st.error(f"**Sell Leader**: {dominant_sell['Broker']} - {dominant_sell['Sell Volume']:,} lot ({dominant_sell_percentage:.1f}%)")
    
    # Broker dominan berdasarkan total volume
    if broker_data:
        dominant_total = max(broker_data, key=lambda x: x['Total Volume'])
        dominant_total_percentage = (dominant_total['Total Volume'] / candle_info['volume'] * 100) if candle_info['volume'] > 0 else 0
        st.info(f"**🏅 Broker Dominan (Total)**: {dominant_total['Broker']} - {dominant_total['Total Volume']:,} lot ({dominant_total_percentage:.1f}% dari total volume candle)")

def show_top_brokers_all_data():
    """Tampilkan top 10 brokers dari semua data yang diupload"""
    if st.session_state.multi_day_df.empty:
        st.info("📊 Tidak ada data transaksi yang tersedia")
        return
    
    df = st.session_state.multi_day_df
    
    # Hitung statistik broker dari semua data
    broker_summary = {}
    
    for _, transaction in df.iterrows():
        broker = transaction['broker']
        action = transaction['action']
        quantity = transaction['quantity']
        
        if broker not in broker_summary:
            broker_summary[broker] = {
                'total_volume': 0,
                'buy_volume': 0,
                'sell_volume': 0,
                'transaction_count': 0
            }
        
        broker_summary[broker]['total_volume'] += quantity
        broker_summary[broker]['transaction_count'] += 1
        
        if action == 'BUY':
            broker_summary[broker]['buy_volume'] += quantity
        else:
            broker_summary[broker]['sell_volume'] += quantity
    
    # Konversi ke list dan urutkan
    all_broker_data = []
    for broker, stats in broker_summary.items():
        total_vol = stats['total_volume']
        buy_vol = stats['buy_volume']
        sell_vol = stats['sell_volume']
        buy_ratio = (buy_vol / total_vol * 100) if total_vol > 0 else 0
        
        all_broker_data.append({
            'Broker': broker,
            'Total Volume': total_vol,
            'Buy Volume': buy_vol,
            'Sell Volume': sell_vol,
            'Buy Ratio %': f"{buy_ratio:.1f}%",
            'Transaction Count': stats['transaction_count'],
            'Avg Trade Size': total_vol / stats['transaction_count'] if stats['transaction_count'] > 0 else 0
        })
    
    # Urutkan berdasarkan volume total (descending)
    all_broker_data.sort(key=lambda x: x['Total Volume'], reverse=True)
    
    # Ambil top 10
    top_10_brokers = all_broker_data[:10]
    
    if not top_10_brokers:
        st.info("Tidak ada data broker yang tersedia")
        return
    
    # Tampilkan metrics overall
    total_all_volume = sum([broker['Total Volume'] for broker in all_broker_data])
    total_all_transactions = sum([broker['Transaction Count'] for broker in all_broker_data])
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Volume All Data", f"{total_all_volume:,} lot")
    with col2:
        st.metric("Total Transaksi", f"{total_all_transactions:,}")
    with col3:
        st.metric("Jumlah Broker Unik", f"{len(all_broker_data)}")
    
    # Tabel top 10 brokers
    st.subheader("📊 Top 10 Brokers - All Time")
    top_10_df = pd.DataFrame(top_10_brokers)
    st.dataframe(top_10_df, use_container_width=True, height=400)
    
    # Visualisasi top brokers
    brokers = [b['Broker'] for b in top_10_brokers]
    volumes = [b['Total Volume'] for b in top_10_brokers]
    
    fig = go.Figure(data=[
        go.Bar(x=brokers, y=volumes, marker_color='lightgreen', name='Total Volume')
    ])
    fig.update_layout(
        title="Top 10 Brokers by Volume (All Data)",
        xaxis_title="Broker Code",
        yaxis_title="Volume (lot)",
        height=400
    )
    st.plotly_chart(fig, use_container_width=True)
    
    # Top 3 overall
    st.subheader("🎯 Top 3 Brokers - All Data")
    
    top_3_overall = top_10_brokers[:3]
    col1, col2, col3 = st.columns(3)
    
    for i, broker in enumerate(top_3_overall, 1):
        with [col1, col2, col3][i-1]:
            percentage = (broker['Total Volume'] / total_all_volume * 100) if total_all_volume > 0 else 0
            st.metric(
                label=f"#{i} {broker['Broker']}",
                value=f"{broker['Total Volume']:,} lot",
                delta=f"{percentage:.1f}% dari total"
            )
            st.write(f"BUY: {broker['Buy Volume']:,} | SELL: {broker['Sell Volume']:,}")
            st.write(f"Tx: {broker['Transaction Count']} | Avg: {broker['Avg Trade Size']:.0f} lot")

def show_all_transactions(all_transactions, selected_timestamp):
    """Tampilkan semua transaksi"""
    if all_transactions:
        st.subheader(f"Semua Transaksi ({len(all_transactions)} transaksi)")
        
        # Siapkan data untuk tabel transaksi
        transactions_data = []
        for trans in all_transactions:
            transactions_data.append({
                'Time': trans['time'],
                'Action': f"🟢 BUY" if trans['action'] == 'BUY' else "🔴 SELL",
                'Broker': trans['broker'],
                'Counterparty': trans.get('counterparty', ''),
                'Quantity': trans['quantity'],
                'Price': trans['price'],
                'Stock': trans.get('stock', ''),
                'Value': trans['quantity'] * trans['price']
            })
        
        transactions_df = pd.DataFrame(transactions_data)
        
        # Tampilkan dengan pagination
        st.dataframe(transactions_df, use_container_width=True, height=300)
        
        # Statistik tambahan
        total_value = transactions_df['Value'].sum()
        avg_trade_size = transactions_df['Quantity'].mean()
        
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Total Nilai Transaksi", f"Rp {total_value:,.0f}")
        with col2:
            st.metric("Rata-rata Ukuran Trade", f"{avg_trade_size:.0f} lot")
        
        # Opsi download
        csv = transactions_df.to_csv(index=False)
        st.download_button(
            label="📥 Download Data Transaksi",
            data=csv,
            file_name=f"transactions_{selected_timestamp.strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv"
        )
    else:
        st.info("Tidak ada data transaksi")

def show_enhanced_candle_detail(selected_timestamp, candle_data):
    """Tampilkan detail lengkap untuk candle yang dipilih"""
    if not selected_timestamp or not candle_data:
        return
    
    # Cari data detail untuk timestamp yang dipilih
    activity_data = None
    candle_info = None
    
    for activity in candle_data['detailed_activity']:
        if activity['timestamp'] == selected_timestamp:
            activity_data = activity
            break
    
    for candle in candle_data['candles']:
        if candle['timestamp'] == selected_timestamp:
            candle_info = candle
            break
    
    if not activity_data or not candle_info:
        st.warning("Tidak ada data detail untuk candle ini")
        return
    
    broker_stats = activity_data['broker_stats']
    all_transactions = activity_data.get('all_transactions', [])
    
    st.subheader(f"🔍 Detail Candle - {selected_timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # GUNAKAN 4 TABS - VERSI DIPERBAIKI
    tab1, tab2, tab3, tab4 = st.tabs([
        "📊 Candle Summary", 
        "👥 Broker Activity", 
        "🏆 Top Brokers All Data",
        "📋 All Transactions"
    ])
    
    with tab1:
        show_candle_summary(candle_info, candle_data)
    
    with tab2:
        # BROKER ACTIVITY UNTUK CANDLE INI SAJA
        if broker_stats:
            st.subheader("👥 Aktivitas Broker - Candle Ini")
            show_broker_activity_for_candle(broker_stats, candle_info)
        else:
            st.info("Tidak ada data broker activity untuk candle ini")
    
    with tab3:
        # TOP BROKERS DARI SEMUA DATA YANG DIUPLOAD
        show_top_brokers_all_data()
    
    with tab4:
        show_all_transactions(all_transactions, selected_timestamp)

def handle_chart_click(click_data):
    """Handle ketika user klik pada chart"""
    if click_data and 'points' in click_data:
        for point in click_data['points']:
            if 'x' in point:
                clicked_time = point['x']
                return clicked_time
    return None

# ===============================
# TATA LETAK LANDSCAPE - DIPERBAIKI
# ===============================

def display_landscape_analysis():
    """Tampilkan analisis dalam layout landscape"""
    st.header("🕯️ Candle & Broker Analysis - Landscape Mode")
    
    if st.session_state.multi_day_df.empty:
        st.error("❌ Tidak ada data transaksi multi-hari. Silakan upload file data terlebih dahulu.")
        return
    
    # BAGIAN 1: KONTROL UTAMA - Horizontal layout
    st.subheader("🎛️ Kontrol Analisis")
    
    control_col1, control_col2, control_col3, control_col4 = st.columns([2, 1, 1, 1])
    
    with control_col1:
        # Pilih timeframe
        timeframe = st.selectbox(
            "Timeframe:",
            options=['5M', '10M', '15M', '30M', '1H'],
            index=2,
            help="Interval waktu untuk setiap candle"
        )
        timeframe_map = {'5M': 5, '10M': 10, '15M': 15, '30M': 30, '1H': 60}
        timeframe_minutes = timeframe_map[timeframe]
    
    # HAPUS KONTROL INDIKATOR MA - SESUAI PERMINTAAN
    
    with control_col2:
        # Tombol generate
        generate_btn = st.button("🔄 Generate Chart", type="primary", use_container_width=True)
    
    with control_col3:
        # Tombol reset
        if st.button("🗑️ Reset Chart", use_container_width=True):
            st.session_state.candle_data = None
            st.session_state.selected_candle = None
            st.success("Chart telah direset!")
    
    with control_col4:
        # Info data
        if st.session_state.transaction_data:
            total_days = len(st.session_state.transaction_data)
            st.info(f"📅 {total_days} Hari Data")
    
    # Handle generate chart
    if generate_btn:
        with st.spinner("Membuat chart dari data multi-hari..."):
            st.session_state.candle_data = create_candle_from_multi_day_data(timeframe_minutes)
            if st.session_state.candle_data and st.session_state.candle_data['candles']:
                st.session_state.selected_candle = st.session_state.candle_data['candles'][-1]['timestamp']
    
    # BAGIAN 2: STATISTIK DATA - Horizontal compact
    if st.session_state.candle_data:
        candle_data = st.session_state.candle_data
        
        st.subheader("📊 Statistik Data")
        stat_col1, stat_col2, stat_col3, stat_col4, stat_col5, stat_col6 = st.columns(6)
        
        with stat_col1:
            st.metric("Total Candle", candle_data['total_candles'])
        with stat_col2:
            st.metric("Total Transaksi", candle_data['total_transactions'])
        with stat_col3:
            st.metric("Timeframe", candle_data['timeframe'])
        with stat_col4:
            days_count = len(st.session_state.transaction_data)
            st.metric("Jumlah Hari", days_count)
        with stat_col5:
            # Hitung rata-rata volume per candle
            avg_volume = np.mean([c['volume'] for c in candle_data['candles']])
            st.metric("Avg Volume", f"{avg_volume:,.0f}")
        with stat_col6:
            # Info date range compact
            st.metric("Rentang Data", candle_data['date_range'].split(' to ')[0])
    
    # BAGIAN 3: CHART DAN SELEKSI CANDLE
    if st.session_state.candle_data:
        candle_data = st.session_state.candle_data
        
        # Seleksi candle dalam layout horizontal
        available_candles = [candle['timestamp'] for candle in candle_data['candles']]
        
        if not available_candles:
            st.warning("Tidak ada candle yang tersedia")
            return
        
        if st.session_state.selected_candle not in available_candles:
            st.session_state.selected_candle = available_candles[-1]
        
        # Layout untuk seleksi candle dan info
        selection_col1, selection_col2, selection_col3 = st.columns([3, 1, 1])
        
        with selection_col1:
            selected_candle_dropdown = st.selectbox(
                "Pilih Candle untuk Analisis Detail:",
                options=available_candles,
                format_func=lambda x: x.strftime('%Y-%m-%d %H:%M'),
                index=available_candles.index(st.session_state.selected_candle),
                key="candle_selector"
            )
            
            if selected_candle_dropdown != st.session_state.selected_candle:
                st.session_state.selected_candle = selected_candle_dropdown
                st.rerun()
        
        with selection_col2:
            if st.session_state.selected_candle:
                for candle in candle_data['candles']:
                    if candle['timestamp'] == st.session_state.selected_candle:
                        price_change = candle['close'] - candle['open']
                        change_percent = (price_change / candle['open'] * 100) if candle['open'] > 0 else 0
                        
                        st.metric(
                            "Perubahan Harga",
                            f"{price_change:+,}",
                            delta=f"{change_percent:+.2f}%"
                        )
                        break
        
        with selection_col3:
            if st.session_state.selected_candle:
                for candle in candle_data['candles']:
                    if candle['timestamp'] == st.session_state.selected_candle:
                        st.metric(
                            "Volume",
                            f"{candle['volume']:,}",
                            help="Volume dalam lot"
                        )
                        break
        
        # Tampilkan chart
        chart_fig = create_interactive_candle_chart(candle_data, st.session_state.selected_candle)
        if chart_fig:
            st.plotly_chart(chart_fig, use_container_width=True, key="main_chart")
            
            # Info interaktivitas
            st.caption("💡 **Tip**: Klik langsung pada chart untuk memilih candle yang berbeda")
            
            # Handle chart click
            try:
                if st.session_state.get("main_chart"):
                    event_data = st.session_state.main_chart
                    clicked_time = handle_chart_click(event_data)
                    if clicked_time and clicked_time != st.session_state.selected_candle:
                        st.session_state.selected_candle = clicked_time
                        st.rerun()
            except:
                pass
        
        # BAGIAN 4: DETAIL CANDLE - Horizontal layout
        if st.session_state.selected_candle:
            # Gunakan expander untuk detail agar tidak memakan terlalu banyak space
            with st.expander(f"📈 Detail Candle - {st.session_state.selected_candle.strftime('%Y-%m-%d %H:%M:%S')}", expanded=True):
                show_enhanced_candle_detail(st.session_state.selected_candle, candle_data)
    
    elif generate_btn:
        st.error("❌ Gagal membuat chart dari data transaksi")

# ===============================
# FUNGSI UTAMA - LANDSCAPE LAYOUT
# ===============================

def main():
    # Header utama
    st.title("📈 Candle & Broker Analysis")
    st.markdown("**Analisis Pembentukan Candle dari Aktivitas Broker** - *Layout Landscape*")
    
    # BAGIAN UPLOAD - Horizontal compact
    st.subheader("📤 Upload Data Transaksi")
    
    upload_col1, upload_col2, upload_col3, upload_col4 = st.columns([2, 2, 1, 1])
    
    with upload_col1:
        selected_date = st.date_input("Tanggal Transaksi:")
    
    with upload_col2:
        uploaded_files = st.file_uploader(
            "Pilih file data:",
            type=['txt'],
            accept_multiple_files=True,
            help="Format: coin_15oktober2025.txt"
        )
    
    with upload_col3:
        if uploaded_files:
            if st.button("📁 Process Files", use_container_width=True):
                process_uploaded_files(uploaded_files, selected_date)
    
    with upload_col4:
        if st.session_state.transaction_data:
            if st.button("🗂️ Clear All", use_container_width=True):
                reset_candle_data()
                st.session_state.transaction_data = {}
                st.success("Semua data telah direset!")
                st.rerun()
    
    # Info data status
    if st.session_state.transaction_data:
        total_days = len(st.session_state.transaction_data)
        total_transactions = len(st.session_state.multi_day_df) if not st.session_state.multi_day_df.empty else 0
        
        info_col1, info_col2, info_col3 = st.columns(3)
        with info_col1:
            st.success(f"📅 {total_days} Hari")
        with info_col2:
            st.success(f"📊 {total_transactions} Transaksi")
        with info_col3:
            dates_list = sorted(st.session_state.transaction_data.keys())
            if dates_list:
                st.info(f"🗓️ {dates_list[0]} to {dates_list[-1]}")
    
    # Separator
    st.markdown("---")
    
    # Tampilkan analisis utama
    if st.session_state.transaction_data:
        display_landscape_analysis()
    else:
        # Tampilkan panduan jika belum ada data
        st.warning("⚠️ Silakan upload file data transaksi untuk memulai analisis")
        
        # Panduan dalam layout horizontal
        guide_col1, guide_col2 = st.columns(2)
        
        with guide_col1:
            st.subheader("📋 Format File")
            st.markdown("""
            - **File teks** (.txt) format transaksi BEI
            - **Nama file**: `coin_15oktober2025.txt`
            - **Format data**: Tab-separated values
            - **Multiple files**: Bisa upload beberapa file sekaligus
            """)
            
            st.subheader("🎯 Cara Penggunaan")
            st.markdown("""
            1. Upload file data transaksi
            2. Pilih timeframe yang diinginkan
            3. Klik 'Generate Chart'
            4. Pilih candle untuk melihat detail
            5. Analisis aktivitas broker
            """)
        
        with guide_col2:
            st.subheader("📊 Fitur Analisis")
            st.markdown("""
            - ✅ **Multi-day aggregation** - Gabungkan data beberapa hari
            - ✅ **Flexible timeframe** - 5M, 10M, 15M, 30M, 1H
            - ✅ **Interactive charts** - Klik candle untuk detail
            - ✅ **Broker analysis** - Aktivitas per broker
            - ✅ **Transaction export** - Download data transaksi
            - ✅ **Top Brokers All Data** - Ranking broker keseluruhan
            - ✅ **Clean charts** - Fokus pada price action murni
            """)
            
            st.subheader("🔍 Interpretasi")
            st.markdown("""
            - 🟢 **Candle hijau**: Harga naik (Close > Open)
            - 🔴 **Candle merah**: Harga turun (Close < Open)
            - 📈 **Volume tinggi**: Likuiditas baik
            - 👥 **Broker dominan**: Pergerakan harga signifikan
            - 🏆 **Top 3**: Broker paling aktif buy/sell
            """)

if __name__ == "__main__":
    main()
