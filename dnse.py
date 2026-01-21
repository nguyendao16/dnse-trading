import logging
import requests
import json
import ssl
import paho.mqtt.client as mqtt
from random import randint
from typing import Literal, Callable, Optional
from orders.order_manager import OrderManager
SideType = Literal['NB', 'NS']
OrderType = Literal['LO', 'MP', 'MTL', 'ATO', 'ATC', 'MOK', 'MAK']

logger = logging.getLogger(__name__)

class DNSE:
    def __init__(self, 
                 username: str, 
                 password: str, 
                 order_manager: OrderManager):
        self._username = username
        self._password = password
        self.orderManager = order_manager
        self._token = None
        self._tradingToken = None
        self._accountId = None
        self._investorId = None
        self._loanPackagesId = None

        self.mqtt_client = None
        self._is_socket_running = False
    
    def login(self):
        try:
            url = 'https://api.dnse.com.vn/auth-service/login'
            _body = {
                "username": self._username,
                "password": self._password
            }
            response = requests.post(url=url, json=_body)
            response.raise_for_status()
            if not response.ok:
                logger.error(f"Error Body: {response.text}")
            data = response.json()
            self._token = data.get('token')

            logger.info('Logged in to DNSE')
        
        except Exception as e:
            logger.error(f"Login failed: {e}")

    def authentication(self, smart_otp=None):
        while True:
            try:
                if smart_otp is None:
                    smart_otp = input('Smart OTP: ')
                
                url = 'https://api.dnse.com.vn/order-service/trading-token'
                _header = {
                    'authorization': f'Bearer {self._token}',
                    'smart-otp': smart_otp 
                }
                response = requests.post(url=url, headers=_header, json={})
                
                if not response.ok:
                    logger.error(f"Error Body: {response.text}")
                    response.raise_for_status()

                data = response.json()
                self._tradingToken = data.get('tradingToken')

                logger.info('Authenticated to DNSE')
                break
            except requests.exceptions.RequestException as e:
                logger.error(f"Authentication failed: {e}")
                logger.info("Re-enter Smart OTP")
                smart_otp = None
            except Exception as e:
                logger.error(f"Unexpected authentication error: {e}")
                logger.info("Re-enter Smart OTP")
                smart_otp = None

    
    def get_accountId(self):
        try:
            url = 'https://api.dnse.com.vn/order-service/accounts'
            _header= {
                'Authorization': f'Bearer {self._token}',
            }
            response = requests.get(url=url, headers=_header)
            response.raise_for_status()
            if not response.ok:
                logger.error(f"Error Body: {response.text}")
            data = response.json().get('accounts')[0]
            self._accountId = data.get('id')
            self._investorId = data.get('investorId')
            
        except Exception as e:
            logger.error(f'Fail to get accountId: {e}')
    
    def get_account_balances(self):
        try:
            url = f'https://api.dnse.com.vn/order-service/account-balances/{self._accountId}'
            _header= {
                'Authorization': f'Bearer {self._token}',
            }
            response = requests.get(url=url, headers=_header)
            if not response.ok:
                logger.error(f"Error Body: {response.text}")
            response.raise_for_status()
            data = response.json()
            self._account_balaces = data
            return self._account_balaces
        
        except Exception as e:
            logger.error(f'Fail to get account balances: {e}')
    
    def get_loanPackagesId(self):
        try:
            url = f'https://api.dnse.com.vn/order-service/v2/accounts/{self._accountId}/loan-packages'
            _header= {
                'Authorization': f'Bearer {self._token}',
            }
            response = requests.get(url=url, headers=_header)
            if not response.ok:
                logger.error(f"Error Body: {response.text}")
            response.raise_for_status()
            data = response.json()
            self._loanPackagesId = data['loanPackages'][0].get('id')

        except Exception as e:
            logger.error(f'Fail to get loanPackagesId: {e}')

    def order(self, 
              symbol: str, 
              side: SideType, 
              orderType: OrderType,
              price: float,
              quantity: int,
            ):
        try:
            if self._accountId is None:
                self.get_accountId()
            
            url = 'https://api.dnse.com.vn/order-service/v2/orders'
            _header= {
                'Authorization': f'Bearer {self._token}',
                'trading-token': self._tradingToken
            }
            _payload = {
                  'symbol': symbol, 
                  'side': side, 
                  'orderType': orderType,
                  'price': price,
                  'quantity': quantity,
                  'loanPackageId': self._loanPackagesId,
                  'accountNo': self._accountId
            }

            data = requests.post(url=url,
                                    headers=_header,
                                    json=_payload
                                )
            if not data.ok:
                logger.error(f"Error Body: {data.text}")
                data.raise_for_status()
            
            logger.info(f'Ordered for {data.json()}')
            self.orderManager.Order_Manager_Gate(self._load_data(data.json(), 'add'), mode='add')
            logger.info(f'Order is sent to Order Manager')
        except requests.exceptions.RequestException as e:
            logger.error(f'Failed to place order for {symbol}: {e}')
            raise
        except Exception as e:
            logger.error(f'Unexpected error placing order: {e}')
            raise
    
    def check_order(self, orderId):
        try:
            url = f'https://api.dnse.com.vn/order-service/v2/orders/{orderId}?accountNo={self._accountId}'
            _header= {
                'Authorization': f'Bearer {self._token}'
            }

            data = requests.get(url=url,
                                headers=_header,
                                )
            if not data.ok:
                logger.error(f"Error checking order {orderId}: {data.text}")
                data.raise_for_status()
            
            logger.info(f'Checked order: {data.json()}')
            return data.json()
        except requests.exceptions.RequestException as e:
            logger.error(f'Failed to check order {orderId}: {e}')
            raise
        except Exception as e:
            logger.error(f'Unexpected error checking order {orderId}: {e}')
            raise


    def cancel_order(self, orderId):
        try:
            url = f'https://api.dnse.com.vn/order-service/v2/orders/{orderId}?accountNo={self._accountId}'
            _header= {
                'Authorization': f'Bearer {self._token}',
                'trading-token': self._tradingToken
            }

            data = requests.delete(url=url, headers=_header)
            if not data.ok:
                logger.error(f"Error canceling order {orderId}: {data.text}")
                data.raise_for_status()
            
            logger.info(f'Canceled order: {data.json()}')
            self.orderManager.Order_Manager_Gate(self._load_data(data.json(), 'cancel'), mode='cancel')
            logger.info(f'Canceled is sent to Order Manager')

        except requests.exceptions.RequestException as e:
            logger.error(f'Failed to cancel order {orderId}: {e}')
            raise
        except Exception as e:
            logger.error(f'Unexpected error canceling order {orderId}: {e}')
            raise
    
    def _load_data(self, data, mode):
        try:
            return {
                'id': data.get('id'),
                'side': data.get('side'),
                'accountNo': data.get('accountNo'),
                'investorId': data.get('investorId'),
                'symbol': data.get('symbol'),
                'price': data.get('price', 0.0),
                'quantity': data.get('quantity', 0),
                'orderType': data.get('orderType'),
                'orderStatus': data.get('orderStatus'),
                'fillQuantity': data.get('fillQuantity', 0),
                'lastQuantity': data.get('lastQuantity', 0),
                'lastPrice': data.get('lastPrice', 0.0),
                'averagePrice': data.get('averagePrice', 0.0),
                'transDate': data.get('transDate'),
                'createdDate': data.get('createdDate'),
                'modifiedDate': data.get('modifiedDate'),
                'taxRate': data.get('taxRate', 0.0),
                'feeRate': data.get('feeRate', 0.0),
                'leaveQuantity': data.get('leaveQuantity', 0),
                'canceledQuantity': data.get('canceledQuantity', 0),
                'priceSecure': data.get('priceSecure', 0.0),
                'custody': data.get('custody'),
                'channel': data.get('channel'),
                'loanPackageId': data.get('loanPackageId'),
                'initialRate': data.get('initialRate', 0.0),
                'error': data.get('error', ''),
                'is_active': 0 if mode == 'cancel' else 1
            }
        except (AttributeError, TypeError) as e:
            logger.error(f'Error loading order data: {e}')
            raise
            raise
    

    def start_websocket(self, on_message_callback: Callable[[dict], None], keepalive=1200):
        """
        Khởi tạo kết nối WebSocket lấy data thị trường.
        :param on_message_callback: Hàm callback để xử lý data nhận được (đã parse sang dict).
        """
        BROKER_HOST = "datafeed-lts-krx.dnse.com.vn"
        BROKER_PORT = 443
        CLIENT_ID_PREFIX = "dnse-price-json-mqtt-ws-sub-"
        client_id = f"{CLIENT_ID_PREFIX}{randint(1000, 2000)}"

        self.mqtt_client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id,
            protocol=mqtt.MQTTv5,
            transport="websockets"
        )

        self.mqtt_client.username_pw_set(self._investorId, self._token)

        self.mqtt_client.tls_set(cert_reqs=ssl.CERT_NONE)
        self.mqtt_client.tls_insecure_set(True)
        self.mqtt_client.ws_set_options(path="/wss")
        
        def on_connect(client, userdata, flags, rc, properties):
            if rc == 0 and client.is_connected():
                logger.info("Connected to MQTT Broker successfully!")
                self._is_socket_running = True
            else:
                logger.error(f"Failed to connect to MQTT Broker, return code {rc}")
                self._is_socket_running = False
        
        def on_disconnect(client, userdata, disconnect_flags, rc, properties):
            if rc != 0:
                logger.warning(f"Unexpected disconnection from MQTT Broker, return code {rc}")
            self._is_socket_running = False

        def on_message(client, userdata, msg):
            try:
                payload = json.JSONDecoder().decode(msg.payload.decode())
                if on_message_callback:
                    on_message_callback(payload)
            except Exception as e:
                logger.error(f"Error parsing message: {e}")

        self.mqtt_client.on_connect = on_connect
        self.mqtt_client.on_disconnect = on_disconnect
        self.mqtt_client.on_message = on_message

        try:
            self.mqtt_client.connect(BROKER_HOST, BROKER_PORT, keepalive=keepalive)
            self.mqtt_client.loop_start()
            logger.info('WebSocket connection initiated')
        except Exception as e:
            logger.error(f"Error connecting to WebSocket: {e}")
            raise

    def subscribe_market_data(self, topic: str):
        """
        Đăng ký nhận dữ liệu từ một topic cụ thể.
        Ví dụ topic: 'plaintext/quotes/krx/mdds/tick/v1/roundlot/symbol/41I1F7000'
        """
        try:
            if self.mqtt_client and self.mqtt_client.is_connected():
                self.mqtt_client.subscribe(topic, qos=1)
                logger.info(f"Subscribed to: {topic}")
            else:
                logger.warning("WebSocket is not connected. Call start_websocket() first.")
        except Exception as e:
            logger.error(f"Error subscribing to topic {topic}: {e}")
            raise

    def stop_websocket(self):
        try:
            if self.mqtt_client:
                self.mqtt_client.loop_stop()
                self.mqtt_client.disconnect()
                logger.info("WebSocket disconnected.")
                self._is_socket_running = False
        except Exception as e:
            logger.error(f"Error stopping websocket: {e}")
            raise

    def trading_setup(self):
        try:
            logger.info('Starting trading setup...')
            self.login()
            self.authentication()
            self.get_accountId()
            self.get_loanPackagesId()
            logger.info('Trading setup completed successfully')
        except Exception as e:
            logger.error(f'Trading setup failed: {e}')
            raise


