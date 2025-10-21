import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import re

# Konfigurasi halaman
st.set_page_config(
    page_title="Candle & Broker Analysis",
    page_icon="🕯️",
    layout="wide"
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
# FUNGSI ANALISIS CANDLE - DIPERBAIKI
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
        
        # Hitung indikator MA
        if len(ohlc_data) > 0:
            df_candles = pd.DataFrame(ohlc_data)
            
            # MA untuk harga
            for window in [5, 10, 20]:
                if len(df_candles) >= window:
                    df_candles[f'MA{window}'] = df_candles['close'].rolling(window=window).mean()
                else:
                    df_candles[f'MA{window}'] = np.nan
            
            # MA untuk volume
            if len(df_candles) >= 20:
                df_candles['volume_MA20'] = df_candles['volume'].rolling(window=20).mean()
            else:
                df_candles['volume_MA20'] = np.nan
            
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
    """Buat chart candle interaktif dengan lebih banyak indikator"""
    if not candle_data or not candle_data['candles']:
        return None
    
    candles = candle_data['candles']
    
    # Buat figure dengan 3 subplots
    fig = make_subplots(
        rows=3, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        subplot_titles=('Harga dengan Moving Average', 'Volume', 'Transaction Count'),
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
    
    # Tambahkan Moving Average
    ma_colors = {'MA5': 'blue', 'MA10': 'orange', 'MA20': 'purple'}
    for ma in ['MA5', 'MA10', 'MA20']:
        ma_values = [candle.get(ma, np.nan) for candle in candles]
        if not all(np.isnan(ma_values)):
            fig.add_trace(
                go.Scatter(
                    x=dates,
                    y=ma_values,
                    mode='lines',
                    line=dict(color=ma_colors.get(ma, 'gray'), width=1),
                    name=ma
                ),
                row=1, col=1
            )
    
    # PERBAIKAN: Highlight selected candle - pastikan berfungsi dengan baik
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
    
    # Tambahkan volume MA20 jika ada
    volume_ma_values = [candle.get('volume_MA20', np.nan) for candle in candles]
    if not all(np.isnan(volume_ma_values)):
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=volume_ma_values,
                mode='lines',
                line=dict(color='purple', width=2),
                name='Volume MA20'
            ),
            row=2, col=1
        )
    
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
        height=800,
        showlegend=True,
        xaxis_rangeslider_visible=False,
        hovermode='x unified'
    )
    
    fig.update_yaxes(title_text='Harga', row=1, col=1)
    fig.update_yaxes(title_text='Volume', row=2, col=1)
    fig.update_yaxes(title_text='Transactions', row=3, col=1)
    
    return fig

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
    
    # Gunakan tabs untuk organisasi yang lebih baik
    tab1, tab2, tab3 = st.tabs(["📊 Candle Summary", "👥 Broker Activity", "📋 All Transactions"])
    
    with tab1:
        # Info candle lengkap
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
    
    with tab2:
        if broker_stats:
            st.subheader("Aktivitas Broker Detail")
            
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
            st.dataframe(broker_df, use_container_width=True)
            
            # Visualisasi top brokers
            if broker_data:
                top_brokers = broker_data[:10]  # Ambil top 10 saja
                brokers = [b['Broker'] for b in top_brokers]
                volumes = [b['Total Volume'] for b in top_brokers]
                
                fig = go.Figure(data=[
                    go.Bar(x=brokers, y=volumes, marker_color='skyblue')
                ])
                fig.update_layout(
                    title="Top 10 Broker by Volume",
                    xaxis_title="Broker Code",
                    yaxis_title="Volume (lot)",
                    height=400
                )
                st.plotly_chart(fig, use_container_width=True)
                
                # Broker dominan
                dominant = max(broker_data, key=lambda x: x['Total Volume'])
                st.info(f"**Broker dominan**: {dominant['Broker']} - {dominant['Total Volume']:,} lot ({dominant['Buy Ratio %']} Buy)")
        else:
            st.info("Tidak ada data broker activity")
    
    with tab3:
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
            st.dataframe(transactions_df, use_container_width=True)
            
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

# PERBAIKAN: Fungsi untuk menangani klik chart yang lebih responsif
def handle_chart_click(click_data):
    """Handle ketika user klik pada chart"""
    if click_data and 'points' in click_data:
        for point in click_data['points']:
            if 'x' in point:
                clicked_time = point['x']
                return clicked_time
    return None

def display_enhanced_candle_analysis():
    """Tampilkan analisis candle yang ditingkatkan"""
    st.header("🕯️ Enhanced Candle & Broker Analysis")
    
    if st.session_state.multi_day_df.empty:
        st.error("❌ Tidak ada data transaksi multi-hari. Silakan upload file data terlebih dahulu.")
        return
    
    # Kontrol di sidebar
    with st.sidebar:
        st.subheader("⚙️ Konfigurasi Chart")
        
        # Pilih timeframe
        timeframe = st.selectbox(
            "Timeframe:",
            options=['5M', '10M', '15M', '30M', '1H'],
            index=2,  # Default 15M
            help="Interval waktu untuk setiap candle"
        )
        
        # Konversi timeframe ke menit
        timeframe_map = {'5M': 5, '10M': 10, '15M': 15, '30M': 30, '1H': 60}
        timeframe_minutes = timeframe_map[timeframe]
        
        # Pilih indikator MA
        st.subheader("Indikator")
        show_ma5 = st.checkbox("MA5", value=True)
        show_ma10 = st.checkbox("MA10", value=True)
        show_ma20 = st.checkbox("MA20", value=True)
        show_volume_ma = st.checkbox("Volume MA20", value=True)
        
        generate_btn = st.button("🔄 Generate Chart", type="primary")
    
    # PERBAIKAN: Handle generate chart dengan lebih baik
    if generate_btn:
        with st.spinner("Membuat chart dari data multi-hari..."):
            # Buat data candle dari data multi-hari
            st.session_state.candle_data = create_candle_from_multi_day_data(timeframe_minutes)
            # Reset selected candle ke terakhir
            if st.session_state.candle_data and st.session_state.candle_data['candles']:
                st.session_state.selected_candle = st.session_state.candle_data['candles'][-1]['timestamp']
    
    # Tampilkan chart jika data tersedia
    if st.session_state.candle_data:
        candle_data = st.session_state.candle_data
        
        # Info statistik
        st.subheader("📈 Statistik Data")
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.metric("Total Candle", candle_data['total_candles'])
        with col2:
            st.metric("Total Transaksi", candle_data['total_transactions'])
        with col3:
            st.metric("Timeframe", candle_data['timeframe'])
        with col4:
            st.metric("Rentang Tanggal", candle_data['date_range'])
        with col5:
            days_count = len(st.session_state.transaction_data)
            st.metric("Jumlah Hari", days_count)
        
        # PERBAIKAN BESAR: Sistem seleksi candle yang lebih responsif
        available_candles = [candle['timestamp'] for candle in candle_data['candles']]
        
        if not available_candles:
            st.warning("Tidak ada candle yang tersedia")
            return
        
        # Gunakan state untuk memastikan selected_candle selalu valid
        if st.session_state.selected_candle not in available_candles:
            st.session_state.selected_candle = available_candles[-1]
        
        # PERBAIKAN: Buat dua kolom untuk seleksi dan info
        col_select, col_info = st.columns([2, 1])
        
        with col_select:
            # Dropdown untuk memilih candle
            selected_candle_dropdown = st.selectbox(
                "Pilih Candle untuk Melihat Detail:",
                options=available_candles,
                format_func=lambda x: x.strftime('%Y-%m-%d %H:%M'),
                index=available_candles.index(st.session_state.selected_candle),
                key="candle_selector"
            )
            
            # Update state jika dropdown berubah
            if selected_candle_dropdown != st.session_state.selected_candle:
                st.session_state.selected_candle = selected_candle_dropdown
                st.rerun()
        
        with col_info:
            # Tampilkan info candle yang dipilih
            if st.session_state.selected_candle:
                for candle in candle_data['candles']:
                    if candle['timestamp'] == st.session_state.selected_candle:
                        price_change = candle['close'] - candle['open']
                        change_percent = (price_change / candle['open'] * 100) if candle['open'] > 0 else 0
                        change_color = "green" if price_change >= 0 else "red"
                        
                        st.metric(
                            f"Perubahan Harga ({st.session_state.selected_candle.strftime('%H:%M')})",
                            f"{price_change:+,}",
                            delta=f"{change_percent:+.2f}%",
                            delta_color="normal" if price_change >= 0 else "inverse"
                        )
                        break
        
        # Tampilkan chart interaktif
        chart_fig = create_interactive_candle_chart(candle_data, st.session_state.selected_candle)
        if chart_fig:
            # PERBAIKAN: Tambahkan event handling untuk klik chart
            chart_plot = st.plotly_chart(
                chart_fig, 
                use_container_width=True, 
                key="main_chart"
            )
            
            # Info interaktivitas
            st.caption("💡 **Tip**: Pilih candle dengan dropdown di atas atau langsung klik pada chart untuk melihat detail")
            
            # PERBAIKAN: Handle klik chart menggunakan event data
            try:
                # Cek jika ada event data dari chart
                if st.session_state.get("main_chart"):
                    event_data = st.session_state.main_chart
                    if event_data and 'points' in event_data:
                        clicked_time = handle_chart_click(event_data)
                        if clicked_time and clicked_time != st.session_state.selected_candle:
                            st.session_state.selected_candle = clicked_time
                            st.rerun()
            except:
                pass
        
        # PERBAIKAN: Tampilkan detail candle yang dipilih - pastikan selalu update
        if st.session_state.selected_candle:
            show_enhanced_candle_detail(st.session_state.selected_candle, candle_data)
        
        # Informasi tambahan
        with st.expander("ℹ️ Panduan Analisis Candle"):
            st.markdown("""
            **Cara Kerja Analisis Candle Multi-Hari:**
            
            1. **Data Aggregasi**: Semua file yang diupload digabungkan menjadi dataset tunggal
            2. **Timeframe Fleksibel**: Pilih interval 5, 10, 15, 30 menit atau 1 jam
            3. **Setiap Candle**: Mewakili semua transaksi dalam periode waktu tertentu
            4. **Interaktivitas**: Klik candle untuk melihat detail broker dan transaksi
            
            **Fitur Analisis:**
            - 📊 **OHLC Data**: Open, High, Low, Close prices
            - 📈 **Moving Average**: MA5, MA10, MA20 untuk trend analysis
            - 👥 **Broker Activity**: Aktivitas per broker dalam setiap candle
            - 📋 **Transaction Details**: Detail lengkap semua transaksi per candle
            - 💾 **Export Data**: Download data transaksi untuk analisis lanjutan
            
            **Cara Interpretasi:**
            - **Candle Hijau**: Harga tutup > harga buka (bullish)
            - **Candle Merah**: Harga tutup < harga buka (bearish)
            - **Volume Tinggi**: Likuiditas tinggi, konfirmasi trend
            - **Broker Dominan**: Broker dengan kontribusi volume terbesar
            """)
    
    elif generate_btn:
        st.error("❌ Gagal membuat chart dari data transaksi")

# ===============================
# FUNGSI UTAMA
# ===============================

def main():
    st.title("🕯️ Enhanced Candle & Broker Analysis")
    st.markdown("Analisis Pembentukan Candle dari Aktivitas Broker - **Multi-Hari & Interaktif**")
    
    # Sidebar untuk upload file
    with st.sidebar:
        st.header("📤 Upload Data")
        
        selected_date = st.date_input("Tanggal Transaksi (jika tidak terdeteksi otomatis):")
        
        uploaded_files = st.file_uploader(
            "Upload File Data Transaksi:",
            type=['txt'],
            accept_multiple_files=True,
            help="Format: coin_15oktober2025.txt atau format BEI lainnya"
        )
        
        if uploaded_files:
            process_uploaded_files(uploaded_files, selected_date)
        
        # Info data yang sudah diupload
        if st.session_state.transaction_data:
            total_days = len(st.session_state.transaction_data)
            total_transactions = len(st.session_state.multi_day_df) if not st.session_state.multi_day_df.empty else 0
            
            st.success(f"📊 Data Terkumpul: {total_days} hari, {total_transactions} transaksi")
            
            # Tampilkan daftar tanggal yang tersedia
            with st.expander("📅 Tanggal Tersedia"):
                for date_str in sorted(st.session_state.transaction_data.keys()):
                    day_transactions = sum(
                        len(broker_data) 
                        for broker_data in st.session_state.transaction_data[date_str].values()
                    )
                    st.write(f"- {date_str}: {day_transactions} transaksi")
        
        # Reset button
        if st.button("🔄 Reset Semua Data", type="secondary"):
            st.session_state.transaction_data = {}
            st.session_state.candle_data = None
            st.session_state.selected_candle = None
            st.session_state.multi_day_df = pd.DataFrame()
            st.session_state.chart_clicked = None
            st.success("Semua data telah direset!")
            st.rerun()
    
    # Status data
    if not st.session_state.transaction_data:
        st.warning("⚠️ Silakan upload file data transaksi terlebih dahulu")
        
        col1, col2 = st.columns(2)
        with col1:
            st.info("""
            **Format File yang Didukung:**
            - File teks (.txt) dengan format transaksi BEI
            - Nama file: `coin_15oktober2025.txt` (tanggal otomatis terdeteksi)
            - Atau file dengan format tab-separated values
            - Bisa upload multiple files sekaligus
            """)
        
        with col2:
            st.info("""
            **Fitur Analisis:**
            - ✅ Multi-day data aggregation
            - ✅ Flexible timeframe (5M, 10M, 15M, 30M, 1H)
            - ✅ Interactive candle selection
            - ✅ Detailed broker activity
            - ✅ Transaction export
            - ✅ Moving average indicators
            """)
    else:
        # Tampilkan analisis candle yang ditingkatkan
        display_enhanced_candle_analysis()

if __name__ == "__main__":
    main()