import time  # Модуль для замера времени между кадрами (dt)
import math  # Математические функции (atan2, sqrt)
import json  # Модуль для сохранения и чтения файла калибровки
from machine import Pin, SPI  # Классы для управления шиной SPI экрана при записи на SD
import display  # Твой построчный драйвер экрана ST7789V2
from keyboard import Keyboard  # Твой драйвер клавиатуры TCA8418
from imu import CardputerIMU  # Твой драйвер датчика Bosch BMI270

CAL_FILE = "/sd/imu_cal.json"  # Путь к файлу калибровки на SD-карте

def save_cal(imu_obj, disp_obj=None):  # Запись смещений нуля на SD-карту с временным отключением SPI экрана
    payload = json.dumps({"gx": imu_obj.gx_offset, "gy": imu_obj.gy_offset, "gz": imu_obj.gz_offset})  # Строка JSON
    if disp_obj is not None:  # Если экран уже был инициализирован
        disp_obj.spi.deinit()  # Временно освобождаем контроллер SPI(1), чтобы не мешать SD-карте
        time.sleep_ms(20)  # Пауза 20 мс для стабилизации шины SD-карты
    with open(CAL_FILE, "w") as f:  # Открываем файл /sd/imu_cal.json на SD-карте
        f.write(payload)  # Записываем строку JSON на карту памяти
        f.flush()  # Сбрасываем буфер записи на флеш
    if disp_obj is not None:  # Если отключали SPI экрана — включаем его обратно
        disp_obj.spi = SPI(1, baudrate=20000000, polarity=1, phase=1, sck=Pin(36), mosi=Pin(35), miso=None)

def load_cal(imu_obj):  # Чтение смещений нуля гироскопа с SD-карты
    try:  # Пробуем открыть файл калибровки
        with open(CAL_FILE, "r") as f:  # Открываем файл только для чтения
            data = json.load(f)  # Загружаем словарь из JSON
        imu_obj.gx_offset = float(data["gx"])  # Восстанавливаем ноль по X
        imu_obj.gy_offset = float(data["gy"])  # Восстанавливаем ноль по Y
        imu_obj.gz_offset = float(data["gz"])  # Восстанавливаем ноль по Z
        return True  # Калибровка успешно загружена с SD-карты
    except Exception:  # Если файла еще нет на карте
        return False  # Нужна первичная калибровка

kb = Keyboard()  # Инициализируем клавиатуру (создает шину I2C на пинах 8 и 9)
imu = CardputerIMU(i2c=kb.i2c)  # Инициализируем датчик BMI270 (экран пока не трогаем!)

# Если файла калибровки еще нет — калибруем и пишем на SD ДО запуска экрана (когда SD-шина 100% свободна)
if not load_cal(imu):  # Если файл /sd/imu_cal.json отсутствует на карте
    print("Calibrating BMI270... Keep Cardputer flat!")  # Выводим статус в консоль
    imu.calibrate_gyro(samples=50)  # Делаем 50 замеров в неподвижном состоянии
    save_cal(imu, disp_obj=None)  # Записываем файл на SD-карту до инициализации экрана
    print("Saved to /sd/imu_cal.json!")  # Подтверждаем успешную запись

disp = display.Display()  # Теперь, когда SD-карта отработала, включаем дисплей!
disp.text_line("Cal loaded from /sd!", 55, display.GREEN)  # Показываем статус на экране
time.sleep_ms(500)  # Короткая пауза 0.5 сек

CX, CY = 160, 67  # Координаты центра мишени уровня на экране 240x135
R_OUTER, R_INNER, R_BUBBLE = 56, 14, 9  # Радиусы внешнего кольца, центра и пузырька
MAX_ANGLE = 45.0  # Максимальный угол отклонения в градусах
roll, pitch = 0.0, 0.0  # Начальные углы крена и тангажа
TAU = 0.4  # Постоянная времени комплементарного фильтра (сек)
last_ms = time.ticks_ms()  # Начальная метка времени (мс)

try:  # Оборачиваем цикл для перехвата остановки по Ctrl+C
    while True:  # Главный бесконечный цикл отрисовки уровня
        key_event = kb.get_key()  # Проверяем буфер клавиатуры
        if key_event is not None:  # Если нажата клавиша
            ch, code = key_event  # Распаковываем символ и код клавиши
            if ch in ('\b', 'q', 'Q') or code == 65:  # Выход по Del или Q
                break  # Прерываем цикл
            if ch == ' ' or code == 68:  # Перекалибровка и перезапись файла по Пробелу
                disp.text_line("Recalibrating...", 55, display.YELLOW)  # Статус на экране
                imu.calibrate_gyro(samples=50)  # Пересчитываем смещения
                save_cal(imu, disp)  # Перезаписываем файл калибровки
                roll, pitch = 0.0, 0.0  # Сбрасываем углы фильтра
                last_ms = time.ticks_ms()  # Обновляем таймер
                continue  # Переходим к следующему кадру

        now_ms = time.ticks_ms()  # Текущее время (мс)
        dt = time.ticks_diff(now_ms, last_ms) / 1000.0  # Длительность кадра (сек)
        last_ms = now_ms  # Обновляем метку времени
        if dt <= 0 or dt > 0.5:  # Защита от скачков таймера
            dt = 0.02  # Стандартный шаг 20 мс

        ax, ay, az = imu.read_accel()  # Читаем акселерометр (g)
        gx, gy, gz = imu.read_gyro()   # Читаем гироскоп (град/с)

        # Оси скорректированы под поворот кристалла BMI270 на плате Cardputer-Adv
        acc_roll = math.atan2(-ax, math.sqrt(ay * ay + az * az)) * 57.29578  # Крен (влево/вправо)
        acc_pitch = math.atan2(ay, math.sqrt(ax * ax + az * az)) * 57.29578  # Тангаж (вперед/назад)
        alpha = TAU / (TAU + dt)  # Коэффициент доверия гироскопу

        roll = alpha * (roll - gy * dt) + (1.0 - alpha) * acc_roll  # Плавный крен
        pitch = alpha * (pitch + gx * dt) + (1.0 - alpha) * acc_pitch  # Плавный тангаж

        dx = (roll / MAX_ANGLE) * (R_OUTER - R_BUBBLE)  # Смещение пузырька по X
        dy = (pitch / MAX_ANGLE) * (R_OUTER - R_BUBBLE)  # Смещение пузырька по Y
        dist = math.sqrt(dx * dx + dy * dy)  # Расстояние от центра мишени
        max_r = R_OUTER - R_BUBBLE  # Максимальный радиус внутри кольца
        if dist > max_r:  # Ограничиваем пузырек стенками кольца
            dx = dx * max_r / dist  # Пропорционально урезаем X
            dy = dy * max_r / dist  # Пропорционально урезаем Y

        bx, by = int(CX + dx), int(CY + dy)  # Экранные координаты пузырька
        is_level = (abs(roll) < 1.5) and (abs(pitch) < 1.5)  # Попадание в горизонт (<1.5 град)
        b_col = display.GREEN if is_level else display.CYAN  # Зеленый в центре, голубой при наклоне

        for y0 in range(0, disp.height, disp.line_h):  # Построчный рендер полосами по 16 пикселей
            h = min(disp.line_h, disp.height - y0)  # Высота текущей полосы
            disp.fb.fill(display.BLACK)  # Очищаем строковый буфер

            if y0 <= 10 < y0 + h + 8: disp.fb.text("LEVEL", 6, 10 - y0, display.YELLOW)  # Заголовок
            if y0 <= 36 < y0 + h + 8: disp.fb.text("R:{:+5.1f}".format(roll), 6, 36 - y0, display.WHITE)  # Крен
            if y0 <= 54 < y0 + h + 8: disp.fb.text("P:{:+5.1f}".format(pitch), 6, 54 - y0, display.WHITE)  # Тангаж
            if y0 <= 78 < y0 + h + 8: disp.fb.text("LEVEL!" if is_level else "TILT", 6, 78 - y0, b_col)  # Статус
            if y0 <= 106 < y0 + h + 8: disp.fb.text("SPC:Cal", 6, 106 - y0, display.CYAN)  # Подсказка пробела
            if y0 <= 120 < y0 + h + 8: disp.fb.text("DEL:Out", 6, 120 - y0, display.RED)  # Подсказка выхода

            disp.fb.ellipse(CX, CY - y0, R_OUTER, R_OUTER, display.WHITE, False)  # Внешний круг мишени
            disp.fb.ellipse(CX, CY - y0, R_INNER, R_INNER, display.YELLOW, False)  # Центральный круг
            disp.fb.hline(CX - R_OUTER, CY - y0, R_OUTER * 2, display.WHITE)  # Горизонтальная линия
            disp.fb.vline(CX, CY - R_OUTER - y0, R_OUTER * 2, display.WHITE)  # Вертикальная линия

            disp.fb.ellipse(bx, by - y0, R_BUBBLE, R_BUBBLE, b_col, True)  # Пузырек
            disp.fb.ellipse(bx - 3, by - 3 - y0, 2, 2, display.WHITE, True)  # Блик

            disp._set_window(0, y0, disp.width - 1, y0 + h - 1)  # Задаем окно полосы
            disp._write_data(memoryview(disp.line_buf)[:disp.width * h * 2])  # Отправляем пиксели

except KeyboardInterrupt:  # Перехват Ctrl+C
    pass  # Переходим к выходу

disp.clear(display.BLACK)  # Очищаем экран
disp.text_line("Bubble Level Closed", 60, display.YELLOW)  # Сообщение при выходе