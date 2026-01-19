import sqlite3
import json
import logging
import threading
import time

logger = logging.getLogger(__name__)

class OrderManager:
    def __init__(self, db_path='./orders/orders.db'):
        try:
            self.conn = sqlite3.connect(db_path, check_same_thread=False)
            logger.info('Database Connected')
            self.cursor = self.conn.cursor()
            self._create_tables()
            self.active_orders = {}
            self.polling_threads = {}
            self.dnse = None
            self._load_active_orders()
        except sqlite3.Error as e:
            logger.error(f'Database initialization error: {e}')
            raise
        except Exception as e:
            logger.error(f'Unexpected error during initialization: {e}')
            raise

    def _create_tables(self):
        try:
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY,
                    side TEXT,
                    accountNo TEXT,
                    investorId TEXT,
                    symbol TEXT,
                    price REAL,
                    quantity INTEGER,
                    orderType TEXT,
                    orderStatus TEXT,
                    fillQuantity INTEGER,
                    lastQuantity INTEGER,
                    lastPrice REAL,
                    averagePrice REAL,
                    transDate TEXT,
                    createdDate TEXT,
                    modifiedDate TEXT,
                    taxRate REAL,
                    feeRate REAL,
                    leaveQuantity INTEGER,
                    canceledQuantity INTEGER,
                    priceSecure REAL,
                    custody TEXT,
                    channel TEXT,
                    loanPackageId INTEGER,
                    initialRate REAL,
                    error TEXT,
                    is_active BOOLEAN DEFAULT 1
                )
            ''')

            self.conn.commit()
            logger.info('Table Loaded')
        except sqlite3.Error as e:
            logger.error(f'Error creating tables: {e}')
            raise

    def _load_active_orders(self):
        try:
            query = "SELECT * FROM orders WHERE is_active = 1"
            
            self.cursor.execute(query)
            rows = self.cursor.fetchall()

            for row in rows:
                order = self._row_to_dict(row)
                if order['is_active'] == 1:
                    self.active_orders[order['id']] = order
            logger.info('Active Orders Loaded')
        except sqlite3.Error as e:
            logger.error(f'Error loading active orders: {e}')
            raise
        except Exception as e:
            logger.error(f'Unexpected error loading active orders: {e}')
            raise

    def _process_order(self, order_data, mode='add'):
        try:
            if mode == 'add':
                self.active_orders[order_data['id']] = order_data
                
                self.cursor.execute('''
                    INSERT OR REPLACE INTO orders (
                        id, side, accountNo, investorId, symbol, price, quantity,
                        orderType, orderStatus, fillQuantity, lastQuantity, lastPrice,
                        averagePrice, transDate, createdDate, modifiedDate,
                        taxRate, feeRate, leaveQuantity, canceledQuantity,
                        priceSecure, custody, channel, loanPackageId,
                        initialRate, error, is_active
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    order_data['id'],
                    order_data['side'],
                    order_data['accountNo'],
                    order_data['investorId'],
                    order_data['symbol'],
                    order_data['price'],
                    order_data['quantity'],
                    order_data['orderType'],
                    order_data['orderStatus'],
                    order_data['fillQuantity'],
                    order_data['lastQuantity'],
                    order_data['lastPrice'],
                    order_data['averagePrice'],
                    order_data['transDate'],
                    order_data['createdDate'],
                    order_data['modifiedDate'],
                    order_data['taxRate'],
                    order_data['feeRate'],
                    order_data['leaveQuantity'],
                    order_data['canceledQuantity'],
                    order_data['priceSecure'],
                    order_data['custody'],
                    order_data['channel'],
                    order_data['loanPackageId'],
                    order_data['initialRate'],
                    order_data['error'],
                    order_data['is_active']
                ))
                self.conn.commit()
                logger.info(f'Added order: {order_data["id"]}')
                
            elif mode in ['update', 'cancel']:
                if order_data['id'] in self.active_orders:
                    if mode == 'cancel' or order_data['is_active'] == 0:
                        order_data['is_active'] = 0
                        if order_data['id'] in self.active_orders:
                            del self.active_orders[order_data['id']]
                    else:
                        self.active_orders[order_data['id']] = order_data

                    self.cursor.execute('''
                        UPDATE orders SET
                            side = ?, 
                            accountNo = ?, 
                            investorId = ?, 
                            symbol = ?, 
                            price = ?,
                            quantity = ?, 
                            orderType = ?, 
                            orderStatus = ?, 
                            fillQuantity = ?,
                            lastQuantity = ?, 
                            lastPrice = ?, 
                            averagePrice = ?, 
                            transDate = ?,
                            createdDate = ?, 
                            modifiedDate = ?, 
                            taxRate = ?, 
                            feeRate = ?,
                            leaveQuantity = ?, 
                            canceledQuantity = ?, 
                            priceSecure = ?,
                            custody = ?, 
                            channel = ?, 
                            loanPackageId = ?, 
                            initialRate = ?,
                            error = ?, 
                            is_active = ?
                        WHERE id = ?
                    ''', (
                        order_data['side'],
                        order_data['accountNo'],
                        order_data['investorId'],
                        order_data['symbol'],
                        order_data['price'],
                        order_data['quantity'],
                        order_data['orderType'],
                        order_data['orderStatus'],
                        order_data['fillQuantity'],
                        order_data['lastQuantity'],
                        order_data['lastPrice'],
                        order_data['averagePrice'],
                        order_data['transDate'],
                        order_data['createdDate'],
                        order_data['modifiedDate'],
                        order_data['taxRate'],
                        order_data['feeRate'],
                        order_data['leaveQuantity'],
                        order_data['canceledQuantity'],
                        order_data['priceSecure'],
                        order_data['custody'],
                        order_data['channel'],
                        order_data['loanPackageId'],
                        order_data['initialRate'],
                        order_data['error'],
                        order_data['is_active'],
                        order_data['id']
                    ))
                    self.conn.commit()
                    logger.info(f'{mode.capitalize()}d order: {order_data["id"]}')
                else:
                    logger.warning(f'Order {order_data["id"]} not found in active orders')
                    
        except sqlite3.Error as e:
            logger.error(f'Error {mode}ing order {order_data.get("id", "unknown")}: {e}')
            raise
        except KeyError as e:
            logger.error(f'Missing required field in order_data during {mode}: {e}')
            raise
        except Exception as e:
            logger.error(f'Unexpected error {mode}ing order: {e}')
            raise

    def _row_to_dict(self, row):
        return {
            'id': row[0],
            'side': row[1],
            'accountNo': row[2],
            'investorId': row[3],
            'symbol': row[4],
            'price': row[5],
            'quantity': row[6],
            'orderType': row[7],
            'orderStatus': row[8],
            'fillQuantity': row[9],
            'lastQuantity': row[10],
            'lastPrice': row[11],
            'averagePrice': row[12],
            'transDate': row[13],
            'createdDate': row[14],
            'modifiedDate': row[15],
            'taxRate': row[16],
            'feeRate': row[17],
            'leaveQuantity': row[18],
            'canceledQuantity': row[19],
            'priceSecure': row[20],
            'custody': row[21],
            'channel': row[22],
            'loanPackageId': row[23],
            'initialRate': row[24],
            'error': row[25],
            'is_active': int(row[26])
        }

    def Order_Manager_Gate(self, data: dict, mode):
        try:
            if mode == 'cancel':
                self._process_order(data, mode='cancel')
                logger.info(f'Canceled order: {data['id']}')
                return
            
            if mode == 'add':
                order_status = data.get('orderStatus', '').lower()
                logger.info(f'Add Order {data['id']}')
                
                if order_status in ['pending', 'pendingnew', 'new']:
                    self._process_order(data, mode='add')
                    self._start_polling(data['id'])
                    
                elif order_status == 'partiallyfilled':
                    self._process_order(data, mode='add')
                    self._start_polling(data['id'])
                    
                elif order_status == 'filled':
                    self._process_order(data, mode='add')
                    self._stop_polling(data['id'])
                    
                elif order_status in ['rejected', 'expired', 'canceled']:
                    data['is_active'] = 0
                    self._process_order(data, mode='add')
                    self._stop_polling(data['id'])
                else:
                    self._process_order(data, mode='add')
                    
            logger.info(f'Order {data["id"]} processed with status: {data.get("orderStatus")}')
            
        except Exception as e:
            logger.error(f'Error in Order_Manager_Gate: {e}')
            raise
    
    def _start_polling(self, order_id):
        """Start polling thread for an order"""
        if order_id in self.polling_threads:
            logger.info(f'Polling already active for order {order_id}')
            return
            
        if not self.dnse:
            logger.warning('DNSE instance not available for polling')
            return
            
        thread = threading.Thread(target=self._polling, args=(order_id,), daemon=True)
        thread.start()
        self.polling_threads[order_id] = thread
        logger.info(f'Started polling for order {order_id}')
    
    def _stop_polling(self, order_id):
        """Stop polling thread for an order"""
        if order_id in self.polling_threads:
            del self.polling_threads[order_id]
            logger.info(f'Stopped polling for order {order_id}')
    
    def _polling(self, order_id):
        """Poll order status every 5 seconds until filled, rejected, or expired"""
        try:
            logger.info(f'Polling started for order {order_id}')
            
            while order_id in self.polling_threads:
                time.sleep(5)
                
                if order_id not in self.polling_threads:
                    break
                    
                try:
                    order_data = self.dnse.check_order(order_id)
                    
                    if not order_data:
                        logger.warning(f'No data returned for order {order_id}')
                        continue
                    
                    loaded_data = self.dnse._load_data(order_data, 'update')
                    order_status = loaded_data.get('orderStatus', '').lower()
                    
                    logger.info(f'Polling order {order_id}: status = {order_status}')
                    
                    # Update order in database
                    if order_status == 'partiallyfilled':
                        self._process_order(loaded_data, mode='update')
                        
                    elif order_status == 'filled':
                        loaded_data['is_active'] = 1
                        self._process_order(loaded_data, mode='update')
                        self._stop_polling(order_id)
                        logger.info(f'Order {order_id} filled, stopped polling')
                        break
                        
                    elif order_status in ['rejected', 'expired', 'canceled']:
                        loaded_data['is_active'] = 0
                        self._process_order(loaded_data, mode='update')
                        self._stop_polling(order_id)
                        logger.info(f'Order {order_id} {order_status}, stopped polling')
                        break
                        
                except Exception as e:
                    logger.error(f'Error polling order {order_id}: {e}')
                    time.sleep(5)
                    
        except Exception as e:
            logger.error(f'Polling thread error for order {order_id}: {e}')
        finally:
            self._stop_polling(order_id)