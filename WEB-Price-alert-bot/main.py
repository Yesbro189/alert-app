import json
import logging
import time
from flask import Flask, request, render_template, redirect, url_for
import requests
from websocket import WebSocketApp
import pygame

app = Flask(__name__)

# Initialize pygame mixer for sound
pygame.mixer.init()

# Forex Pairs and their target prices
symbols = ['OANDA:EURUSD', 'OANDA:GBPUSD', 'OANDA:USDJPY', 'BINANCE:BTCUSDT', 'OANDA:XAUUSD',]

# Placeholder for storing alerts (in a real app, this would be stored in a database)
alerts = {}

# Telegram Bot configuration
TELEGRAM_TOKEN = '7787433835:AAFAwlpmCu4NCem1bmwmNCnK_NUuaK5g_no'  # Replace with your Telegram bot token
CHAT_ID = '1778202917'  # Replace with your chat ID

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Function to send message to Telegram
def send_telegram_message(message):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        params = {
            "chat_id": CHAT_ID,
            "text": message,
            "parse_mode": "HTML"
        }
        response = requests.get(url, params=params)
        if response.status_code == 200:
            logging.info("Alert sent to Telegram successfully.")
        else:
            logging.error(f"Failed to send alert to Telegram. Status code: {response.status_code}")
    except Exception as e:
        logging.error(f"Error sending message to Telegram: {e}")

# Function to play sound when an alert is triggered
def play_alert_sound():
    try:
        # Provide the correct file path to your sound file (no file://)
        sound_path = "C:\\Users\\aryan\\OneDrive\\Documents\\WEB-Price-alert-bot\\mixkit-urgent-simple-tone-loop-2976.wav"  # Replace with your sound file path
        sound = pygame.mixer.Sound(sound_path)  # Make sure the sound file path is correct
        sound.play()
        logging.info(f"Sound played successfully: {sound_path}")
        time.sleep(2)  # Wait for sound to play
    except Exception as e:
        logging.error(f"Error playing sound: {e}")

# WebSocket message handler to fetch live price updates
def on_message(ws, message):
    try:
        while "~m~" in message:
            # Parse TradingView's "~m~" format
            msg_length_index = message.find("~m~") + 3
            msg_length_end = message.find("~m~", msg_length_index)
            if msg_length_end == -1:
                break
            msg_length = int(message[msg_length_index:msg_length_end])
            message = message[msg_length_end + 3:]
            payload = message[:msg_length]
            message = message[msg_length:]

            # Skip heartbeat messages
            if payload.startswith("~h~"):
                continue

            # Try parsing the payload as JSON
            data = json.loads(payload)

            # Look for 'qsd' messages (quote data)
            if 'm' in data and data['m'] == 'qsd':
                price_data = data.get('p', [])[1]
                symbol = price_data.get('n')  # Get the symbol from the message
                if symbol in symbols and 'lp' in price_data.get('v', {}):
                    current_price = float(price_data['v']['lp'])  # Last price
                    logging.info(f"Symbol: {symbol}, Last Price: {current_price}")

                    # Check if the symbol has any alerts set
                    if symbol in alerts:
                        for alert in alerts[symbol]:
                            alert_price = alert['alert_price']
                            alert_type = alert['alert_type']

                            # Check if the alert has already been triggered
                            if alert.get('alert_triggered', False):
                                logging.info(f"Alert for {symbol} has already been triggered. Skipping.")
                                continue

                            # Trigger alert when price reaches or crosses the alert price
                            if alert_type == "upside" and current_price >= alert_price:
                                alert_message = f"⏰🔔 ALERT: {symbol} price reached or crossed above target price of {alert_price} at {current_price}"
                                logging.info(alert_message)
                                send_telegram_message(alert_message)
                                play_alert_sound()  # Play sound when the alert is triggered
                                alert['alert_triggered'] = True  # Mark alert as triggered

                            elif alert_type == "downside" and current_price <= alert_price:
                                alert_message = f"⏰🔔 ALERT: {symbol} price reached or crossed below target price of {alert_price} at {current_price}"
                                logging.info(alert_message)
                                send_telegram_message(alert_message)
                                play_alert_sound()  # Play sound when the alert is triggered
                                alert['alert_triggered'] = True  # Mark alert as triggered

    except Exception as e:
        logging.error(f"Error parsing message: {e}")
        logging.debug(f"Raw message: {message}")

# WebSocket error handling
def on_error(ws, error):
    logging.error(f"WebSocket error: {error}")

# WebSocket connection closed
def on_close(ws, close_status_code, close_msg):
    logging.info("WebSocket connection closed")
    logging.info("Attempting to reconnect...")
    time.sleep(5)
    main()

# WebSocket opened
def on_open(ws):
    logging.info("WebSocket connection opened")
    try:
        # Create a session
        session_message = {
            "m": "quote_create_session",
            "p": ["session_1"]
        }
        ws.send(f'~m~{len(json.dumps(session_message))}~m~{json.dumps(session_message)}')

        # Wait for a moment to ensure session creation
        time.sleep(1)

        # Add each symbol to the session
        for symbol in symbols:
            symbol_message = {
                "m": "quote_add_symbols",
                "p": ["session_1", symbol]
            }
            ws.send(f'~m~{len(json.dumps(symbol_message))}~m~{json.dumps(symbol_message)}')

            logging.info(f"Subscription message sent for {symbol}")
    except Exception as e:
        logging.error(f"Error during on_open initialization: {e}")

# WebSocket URL for TradingView
url = "wss://prodata.tradingview.com/socket.io/websocket"

# Start the WebSocket connection
def main():
    ws = WebSocketApp(
        url,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close
    )
    ws.on_open = on_open
    ws.run_forever()

# Route to display the main form
@app.route('/')
def index():
    return render_template('index.html')

# Route to handle the form submission
@app.route('/set_alert', methods=['POST'])
def set_alert():
    try:
        # Get form data
        symbol = request.form['symbol']
        alert_price = request.form['alert_price']
        alert_type = request.form['alert_type']

        # Convert the alert price to a float and check for errors
        try:
            alert_price = float(alert_price)
        except ValueError:
            logging.error("Invalid alert price entered.")
            return "Invalid price format. Please enter a valid number.", 400

        # Create the alert if it doesn't already exist
        if symbol not in alerts:
            alerts[symbol] = []

        # Store the alert in the list for the symbol
        alerts[symbol].append({'alert_price': alert_price, 'alert_type': alert_type, 'alert_triggered': False})

        # Send confirmation to Telegram
        alert_message = f"⏰🔔 {symbol} alert set: {alert_type.capitalize()} alert at {alert_price}"
        send_telegram_message(alert_message)

        logging.info(f"Alert set for {symbol}: {alert_type} at {alert_price}")

        return redirect(url_for('index'))  # Redirect back to the main page after setting alert

    except Exception as e:
        logging.error(f"Error setting alert: {e}")
        return "Error setting the alert. Please try again later.", 500

if __name__ == "__main__":
    # Start the WebSocket in a separate thread to listen for prices
    import threading
    threading.Thread(target=main, daemon=True).start()

    # Start the Flask app
    app.run(debug=True)