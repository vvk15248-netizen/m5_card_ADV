import sys  # Модуль управления списком загруженных модулей
import time  # Модуль для работы со временем и задержками
from machine import Pin, ADC, RTC  # Классы пинов, АЦП батареи и часов RTC
import display  # Цвета и константы драйвера ST7789V2
import hw  # Единые экземпляры дисплея и клавиатуры

disp = hw.disp  # Берем общий экземпляр дисплея
kb = hw.kb  # Берем общий экземпляр клавиатуры
rtc = RTC()  # Получаем доступ к аппаратным часам ESP32-S3

bat_adc = ADC(Pin(10))  # Подключаем АЦП к пину батареи GPIO 10
bat_adc.atten(ADC.ATTN_11DB)  # Расширяем диапазон измерения АЦП до 3.3 В


def get_battery():  # Чтение напряжения АКБ и расчет процентов заряда
    uv = 0  # Накопитель микровольт для усреднения шумов АЦП
    for _ in range(8):  # Делаем 8 быстрых замеров
        uv += bat_adc.read_uv()  # Читаем откалиброванное напряжение в микровольтах
    volts = (uv / 8.0 / 1000000.0) * 2.0  # Переводим в вольты (учет делителя 1:2)
    pct = int((volts - 3.30) / (4.20 - 3.30) * 100)  # Переводим 3.3V..4.2V в 0..100%
    pct = max(0, min(100, pct))  # Ограничиваем результат в пределах 0..100%
    return pct, volts  # Возвращаем проценты и напряжение в вольтах


FONT_5X7 = {  # Битовые карты цифр 0-9 и двоеточия (5x7 пикс.)
    '0': (0x1F, 0x11, 0x11, 0x11, 0x1F), '1': (0x00, 0x12, 0x1F, 0x10, 0x00),
    '2': (0x1D, 0x15, 0x15, 0x15, 0x17), '3': (0x15, 0x15, 0x15, 0x15, 0x1F),
    '4': (0x07, 0x04, 0x04, 0x04, 0x1F), '5': (0x17, 0x15, 0x15, 0x15, 0x1D),
    '6': (0x1F, 0x15, 0x15, 0x15, 0x1D), '7': (0x01, 0x01, 0x1D, 0x03, 0x01),
    '8': (0x1F, 0x15, 0x15, 0x15, 0x1F), '9': (0x17, 0x15, 0x15, 0x15, 0x1F),
    ':': (0x00, 0x0A, 0x00, 0x0A, 0x00)
}


def draw_big_clock(text, x0, y_top, y_strip, scale, color):  # Отрисовка крупных цифр в полосе 16px
    cx = x0  # Текущая координата X для очередного символа
    for ch in text:  # Проходим по каждому символу строки ("ЧЧ:ММ:СС")
        glyph = FONT_5X7.get(ch)  # Берем 5 столбцов пикселей для текущей цифры
        if glyph:  # Если символ найден в словаре
            for col_i in range(5):  # Проходим по 5 колонкам ширины символа
                col_bits = glyph[col_i]  # Битовая маска вертикального столбца
                for row_i in range(7):  # Проходим по 7 строкам высоты символа
                    if col_bits & (1 << row_i):  # Если конкретный пиксель цифры включен
                        py = y_top + row_i * scale  # Экранная координата Y блока
                        disp.fb.fill_rect(cx + col_i * scale, py - y_strip, scale - 1, scale - 1, color)
        cx += 6 * scale  # Сдвигаем X вправо для следующей цифры


def sleep_mode():  # Режим сна: гасим экран и подсветку, часы идут
    disp.bl.value(0)  # Выключаем подсветку дисплея
    disp._write_cmd(0x10)  # Переводим матрицу ST7789 в сон
    while True:  # Ждем нажатия любой клавиши для пробуждения
        if kb.get_key() is not None:  # Если нажата любая кнопка
            break  # Выходим из сна
        time.sleep_ms(100)  # Опрос клавиатуры раз в 100 мс
    disp._write_cmd(0x11)  # Будим контроллер дисплея
    time.sleep_ms(120)  # Пауза для стабилизации питания матрицы
    disp.bl.value(1)  # Включаем подсветку обратно


def manual_set_time():  # Ручная установка времени и даты с клавиатуры
    t = list(rtc.datetime())  # Текущее время: [год, мес, день, дн_нед, час, мин, сек, мкс]
    fields = (4, 5, 2, 1, 0)  # Индексы полей: Часы, Минуты, День, Месяц, Год
    names = ("Hour", "Min", "Day", "Month", "Year")  # Названия полей для подсказки
    idx = 0  # Текущее редактируемое поле (начинаем с часов)
    while True:  # Цикл настройки
        disp.clear(display.BLACK)  # Очищаем экран
        disp.text_line("SET: " + names[idx] + " (W/S:+- A/D:Next)", 12, display.YELLOW)
        disp.text_line("Time: {:02d}:{:02d}".format(t[4], t[5]), 45, display.GREEN)
        disp.text_line("Date: {:02d}.{:02d}.{:04d}".format(t[2], t[1], t[0]), 70, display.CYAN)
        disp.text_line("ENTER: Save   DEL: Cancel", 108, display.WHITE)
        while True:  # Ждем нажатия клавиши
            ev = kb.get_key()  # Опрашиваем клавиатуру
            if ev is not None:  # Если кнопка нажата
                ch, code = ev  # Распаковываем символ и код
                f_i = fields[idx]  # Индекс поля в списке времени t
                if ch in ('w', 'W', ';'):  # Увеличиваем значение (+1)
                    if f_i == 4:
                        t[4] = (t[4] + 1) % 24  # Часы 0..23
                    elif f_i == 5:
                        t[5] = (t[5] + 1) % 60  # Минуты 0..59
                    elif f_i == 2:
                        t[2] = (t[2] % 31) + 1  # День 1..31
                    elif f_i == 1:
                        t[1] = (t[1] % 12) + 1  # Месяц 1..12
                    elif f_i == 0:
                        t[0] += 1  # Год +1
                    break  # Перерисовываем экран
                elif ch in ('s', 'S', '.'):  # Уменьшаем значение (-1)
                    if f_i == 4:
                        t[4] = (t[4] - 1) % 24  # Часы назад
                    elif f_i == 5:
                        t[5] = (t[5] - 1) % 60  # Минуты назад
                    elif f_i == 2:
                        t[2] = 31 if t[2] <= 1 else t[2] - 1  # День назад
                    elif f_i == 1:
                        t[1] = 12 if t[1] <= 1 else t[1] - 1  # Месяц назад
                    elif f_i == 0:
                        t[0] = max(2024, t[0] - 1)  # Год назад
                    break  # Перерисовываем экран
                elif ch in ('a', 'A', 'd', 'D', ',', '/'):  # Переключение между полями
                    step = -1 if ch in ('a', 'A', ',') else 1  # Направление
                    idx = (idx + step) % len(fields)  # Переходим по кругу
                    break  # Перерисовываем экран
                elif ch == '\n' or code == 67:  # Enter — сохраняем новое время
                    t[6] = 0  # Обнуляем секунды
                    rtc.datetime(tuple(t))  # Записываем в аппаратные часы
                    return  # Возвращаемся в меню
                elif ch == '\b' or code == 65:  # Del — отмена без сохранения
                    return  # Возвращаемся в меню
            time.sleep_ms(20)  # Пауза в ожидании нажатия


def show_stub(title):  # Экран-заглушка для неподключенных пунктов
    disp.clear(display.BLACK)  # Очищаем экран черным
    disp.text_line(title, 20, display.YELLOW)  # Выводим название раздела
    disp.text_line("In development...", 55, display.CYAN)  # Выводим статус разработки
    disp.text_line("DEL: Back", 108, display.WHITE)  # Подсказка для возврата
    while True:  # Ждем нажатия клавиши возврата
        ev = kb.get_key()  # Опрашиваем клавиатуру
        if ev is not None:  # Если клавиша нажата
            ch, code = ev  # Распаковываем символ и код
            if ch == '\b' or code == 65 or ch == '\n' or code == 67:  # Del или Enter
                return  # Возвращаемся в главное меню
        time.sleep_ms(20)  # Пауза между опросами


MENU_ITEMS = ["1. Bubble Level", "2. TV Remote (Philips)", "3. Set Time & Date", "4. System Info"]
state = "CLOCK"  # Текущий режим экрана: "CLOCK" или "MENU"
selected = 0  # Индекс выделенного пункта меню
bat_pct, bat_v = get_battery()  # Начальный замер заряда батареи
last_bat_ms = time.ticks_ms()  # Таймер обновления батареи (раз в 3 сек)

try:  # Защита цикла для выхода по Ctrl+C
    while True:  # Главный цикл интерфейса
        ev = kb.get_key()  # Опрашиваем клавиатуру
        if ev is not None:  # Если нажата клавиша
            ch, code = ev  # Распаковываем символ и код
            if state == "CLOCK":  # Управление на главном экране с часами
                if ch == '\n' or code == 67 or ch in ('m', 'M'):  # Enter или M — открыть меню
                    state = "MENU"  # Переключаемся в подменю
                elif ch in ('t', 'T'):  # T — ручная установка времени
                    manual_set_time()  # Открываем экран настройки
                elif ch in ('z', 'Z'):  # Z — кнопка засыпания экрана
                    sleep_mode()  # Переходим в сон до нажатия
                elif ch in ('\b', 'q', 'Q') or code == 65:  # Del или Q — выход в REPL
                    break  # Завершаем программу
            elif state == "MENU":  # Управление внутри подменю
                if ch in ('w', 'W', ';'):  # Курсор вверх
                    selected = (selected - 1) % len(MENU_ITEMS)  # Переход по кругу вверх
                elif ch in ('s', 'S', '.'):  # Курсор вниз
                    selected = (selected + 1) % len(MENU_ITEMS)  # Переход по кругу вниз
                elif ch == '\n' or code == 67:  # Enter — запуск выбранного пункта
                    if selected == 1:  # Пункт "2. TV Remote (Philips)"
                        sys.modules.pop('tv_remote', None)  # Сбрасываем кэш для повторного запуска
                        import tv_remote  # Запускаем модуль ИК-пульта
                    elif selected == 2:  # Пункт "3. Set Time & Date"
                        manual_set_time()  # Открываем настройку времени
                    else:  # Остальные пункты пока открывают заглушки
                        show_stub(MENU_ITEMS[selected])  # Показываем заглушку
                elif ch in ('\b', 'q', 'Q') or code == 65:  # Del или Q — возврат на часы
                    state = "CLOCK"  # Возвращаемся к часам

        if time.ticks_diff(time.ticks_ms(), last_bat_ms) > 3000:  # Раз в 3 секунды обновляем АКБ
            bat_pct, bat_v = get_battery()  # Перечитываем напряжение на GPIO 10
            last_bat_ms = time.ticks_ms()  # Сбрасываем таймер батареи

        dt = rtc.datetime()  # Читаем текущие дату и время из RTC
        time_str = "{:02d}:{:02d}:{:02d}".format(dt[4], dt[5], dt[6])  # Форматируем время "ЧЧ:ММ:СС"
        date_str = "{:02d}.{:02d}.{:04d}".format(dt[2], dt[1], dt[0])  # Форматируем дату "ДД.ММ.ГГГГ"
        bat_col = display.RED if bat_pct < 20 else (display.YELLOW if bat_pct < 50 else display.GREEN)

        for y0 in range(0, disp.height, disp.line_h):  # Построчная отрисовка полосами по 16px
            h = min(disp.line_h, disp.height - y0)  # Высота текущей полосы
            disp.fb.fill(display.BLACK)  # Очищаем строковый буфер

            if state == "CLOCK":  # Главный экран: дата, батарея, часы
                if y0 <= 6 < y0 + h + 8:  # Верхняя строка: дата и батарея
                    disp.fb.text(date_str, 6, 6 - y0, display.CYAN)  # Выводим дату
                    disp.fb.text("{:3d}%".format(bat_pct), 165, 6 - y0, bat_col)  # Процент заряда
                    disp.fb.rect(203, 5 - y0, 28, 10, display.WHITE)  # Корпус иконки батареи
                    disp.fb.fill_rect(231, 7 - y0, 2, 6, display.WHITE)  # Плюсовой контакт батареи
                    fill_w = int(24 * bat_pct / 100)  # Ширина шкалы заряда
                    if fill_w > 0:  # Если заряд больше нуля
                        disp.fb.fill_rect(205, 7 - y0, fill_w, 6, bat_col)  # Заливка заряда
                draw_big_clock(time_str, 4, 46, y0, 5, display.GREEN)  # Крупные часы по центру
                if y0 <= 118 < y0 + h + 8:  # Нижняя строка управления
                    disp.fb.text("ENT:Menu T:Set Z:Sleep DEL:Out", 4, 118 - y0, display.WHITE)

            elif state == "MENU":  # Экран подменю
                if y0 <= 6 < y0 + h + 8:  # Заголовок меню и мелкие часы
                    disp.fb.text("MAIN MENU", 8, 6 - y0, display.YELLOW)
                    disp.fb.text(time_str[:5], 190, 6 - y0, display.CYAN)
                for idx, item in enumerate(MENU_ITEMS):  # Список пунктов подменю
                    iy = 30 + idx * 22  # Координата Y пункта
                    if y0 - 18 <= iy < y0 + h:  # Если пункт попадает в полосу
                        if idx == selected:  # Выделенный пункт подсвечиваем зеленым
                            disp.fb.fill_rect(6, iy - 3 - y0, 228, 16, display.GREEN)
                            disp.fb.text("> " + item, 10, iy - y0, display.BLACK)
                        else:  # Остальные пункты белым цветом
                            disp.fb.text("  " + item, 10, iy - y0, display.WHITE)
                if y0 <= 118 < y0 + h + 8:  # Нижняя подсказка в меню
                    disp.fb.text("W/S:Nav ENT:Ok DEL:Back", 24, 118 - y0, display.CYAN)

            disp._set_window(0, y0, disp.width - 1, y0 + h - 1)  # Задаем окно полосы на дисплее
            disp._write_data(memoryview(disp.line_buf)[:disp.width * h * 2])  # Отправляем пиксели в SPI

        time.sleep_ms(50)  # Пауза между кадрами (~20 FPS)

except KeyboardInterrupt:  # Перехват Ctrl+C из REPL
    pass  # Переходим к очистке экрана

disp.clear(display.BLACK)  # Очищаем экран при выходе
disp.text_line("Menu Closed", 60, display.YELLOW)  # Сообщение при выходе в REPL
