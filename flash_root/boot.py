import network  # Модуль для работы с Wi-Fi
import time  # Модуль для задержек и таймеров
import webrepl  # Модуль удаленной консоли WebREPL
import os  # Модуль для работы с файловой системой
import sys  # Модуль системных путей Python
from machine import Pin, SPI  # Классы пинов и аппаратного контроллера SPI
import sdcard  # Драйвер SD-карты из корня /

SSID = 'TS_2.4G_5F94'  # Имя домашней точки доступа Wi-Fi
PASSWORD = '31015F94'  # Пароль от сети Wi-Fi

STATIC_IP = '192.168.1.200'  # Постоянный IP-адрес платы в сети
SUBNET = '255.255.255.0'  # Маска подсети
GATEWAY = '192.168.1.254'  # IP-адрес шлюза (роутера)
DNS = '192.168.1.254'  # Адрес DNS-сервера

# 1. Сначала поднимаем Wi-Fi и WebREPL (доступ к плате гарантирован всегда)
wlan = network.WLAN(network.STA_IF)  # Создаем интерфейс Wi-Fi клиента
wlan.active(True)  # Включаем радиомодуль Wi-Fi
wlan.config(pm=wlan.PM_NONE)  # Отключаем энергосбережение для стабильного пинга
wlan.ifconfig((STATIC_IP, SUBNET, GATEWAY, DNS))  # Задаем статические сетевые настройки

if not wlan.isconnected():  # Если соединение еще не установлено
    print('Подключение к Wi-Fi...')  # Сообщаем о старте подключения
    wlan.connect(SSID, PASSWORD)  # Запускаем подключение к точке доступа
    timeout = 15  # Таймаут ожидания подключения 15 секунд
    while not wlan.isconnected() and timeout > 0:  # Ждем подключения по секунде
        time.sleep(1)  # Пауза 1 секунда
        timeout -= 1  # Уменьшаем счетчик ожидания

if wlan.isconnected():  # Если Wi-Fi успешно подключен
    print('Готово! Постоянный IP:', wlan.ifconfig()[0])  # Выводим текущий IP платы
    webrepl.start(password='6306')  # Запускаем WebREPL с заданным паролем
else:  # Если подключиться не удалось
    print('Ошибка: не удалось подключиться к Wi-Fi')  # Выводим сообщение об ошибке сети

# 2. Монтируем SD-карту на аппаратный контроллер SPI(2) (SPI3_HOST, 4 МГц)
try:  # Защищаем инициализацию от сбоев карты
    sd_spi = SPI(2, baudrate=4000000, polarity=0, phase=0, sck=Pin(40), mosi=Pin(14), miso=Pin(39))
    sd = sdcard.SDCard(sd_spi, Pin(12), baudrate=4000000)  # Запускаем SD-карту на 4 МГц
    os.mount(sd, '/sd')  # Подключаем карту в каталог /sd
    os.chdir('/sd')  # Переходим в рабочую папку /sd
    sys.path.append('/sd')  # Добавляем /sd в пути поиска модулей
    print('SD-карта смонтирована (/sd) на аппаратном SPI(2)')  # Сообщаем об успешном запуске
except Exception as e:  # Перехват ошибок инициализации карты
    print('Ошибка SD:', e)  # Выводим текст ошибки в консоль

