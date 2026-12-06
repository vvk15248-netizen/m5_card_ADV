import gc  # Модуль сборщика мусора для управления оперативной памятью
import time  # Модуль для работы со временем и задержками
from display import Display, BLACK, GREEN, CYAN, YELLOW  # Импортируем драйвер экрана и цвета из display.py
from keyboard import Keyboard  # Импортируем драйвер клавиатуры из keyboard.py
from imu import CardputerIMU  # Импортируем нашу обертку датчика движения из imu.py

gc.collect()  # Очищаем оперативную память перед загрузкой 8 КБ прошивки датчика BMI270

lcd = Display()  # Инициализируем дисплей Cardputer-Adv
kb = Keyboard()  # Инициализируем клавиатуру

lcd.clear(BLACK)  # Очищаем экран черным цветом
lcd.text_line("BMI270 IMU Initializing", 0, CYAN, BLACK)  # Выводим заголовок (Y=0)
lcd.text_line("Loading 8KB firmware...", 28, YELLOW, BLACK)  # Сообщаем о загрузке микрокода в датчик (Y=28)
lcd.text_line("Keep device flat & still!", 48, GREEN, BLACK)  # Просим не двигать плату во время калибровки (Y=48)

imu = CardputerIMU(i2c=kb.i2c, addr=0x69)  # Создаем объект датчика (занимает ~1.5-2 секунды на заливку конфига)
imu.calibrate_gyro(samples=40)  # Калибруем нулевую точку гироскопа (40 замеров в покое)

lcd.clear(BLACK)  # Очищаем экран перед переходом в рабочий режим отображения
lcd.text_line("BMI270 Live Data (Esc:Exit)", 0, CYAN, BLACK)  # Заголовок рабочего экрана (Y=0)

while True:  # Основной бесконечный цикл опроса датчика и обновления экрана
    res = kb.get_key()  # Проверяем нажатие клавиш на клавиатуре
    if res:  # Если клавиша была нажата
        ch, key_code = res  # Распаковываем символ и аппаратный код клавиши
        if key_code == 1:  # Если нажата клавиша Esc (код 1)
            lcd.clear(BLACK)  # Очищаем экран перед выходом
            break  # Прерываем цикл и завершаем тест
        elif key_code == 46:  # Если нажата клавиша 'o' (код 46) — повторная калибровка нуля (Offset)
            lcd.text_line("Calibrating zero...", 108, YELLOW, BLACK)  # Выводим статус калибровки внизу экрана
            imu.calibrate_gyro(samples=40)  # Перекалибровываем ноль в текущем положении

    ax, ay, az = imu.read_accel()  # Считываем ускорение / наклон корпуса по осям X, Y, Z (в g)
    gx, gy, gz = imu.read_gyro()   # Считываем угловую скорость поворота по осям X, Y, Z (в град/с)

    # Форматируем и выводим значения ускорения (наклона) на экран:
    lcd.text_line(f"ACC X:{ax:+6.2f}g  Y:{ay:+6.2f}g", 24, GREEN, BLACK)  # Ускорение по X и Y (Y=24)
    lcd.text_line(f"ACC Z:{az:+6.2f}g", 42, GREEN, BLACK)                 # Ускорение по вертикальной оси Z (Y=42)

    # Форматируем и выводим значения отклонения / скорости поворота (гироскоп) на экран:
    lcd.text_line(f"GYR X:{gx:+6.1f}   Y:{gy:+6.1f}", 68, CYAN, BLACK)    # Скорость поворота вокруг X и Y (Y=68)
    lcd.text_line(f"GYR Z:{gz:+6.1f}  (o:Zero)", 86, CYAN, BLACK)         # Скорость поворота вокруг Z и подсказка 'o' (Y=86)

    time.sleep_ms(40)  # Пауза 40 миллисекунд (обновление данных 25 раз в секунду)