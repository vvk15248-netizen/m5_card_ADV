import gc  # Сборщик мусора для очистки памяти
import time  # Модуль для работы со временем
import hw  # Общие объекты дисплея и клавиатуры
from display import BLACK, GREEN, CYAN, YELLOW  # Палитра цветов экрана
from ir import PhilipsIR, PHILIPS_MONITOR_KEYS  # ИК-драйвер и карта кнопок Philips

gc.collect()  # Очищаем ОЗУ перед запуском пульта
disp = hw.disp  # Берем единый экземпляр дисплея
kb = hw.kb  # Берем единый экземпляр клавиатуры
ir = PhilipsIR(pin_num=44)  # Инициализируем ИК-передатчик на GPIO 44


def draw_ui(status="Ready (Esc = Exit)"):  # Функция отрисовки интерфейса пульта
    disp.clear(BLACK)  # Очищаем весь экран черным цветом
    disp.text_line("Mode: Philips TV Remote", 0, CYAN, BLACK)  # Заголовок режима сверху экрана
    disp.text_line("p:Power  s:Source  o:Opts", 24, GREEN, BLACK)  # Подсказка питания, входа и опций
    disp.text_line("+/-:Vol   m:Mute", 44, GREEN, BLACK)  # Подсказка громкости и отключения звука
    disp.text_line("Arrows:Nav  Enter:OK", 64, GREEN, BLACK)  # Подсказка навигации и подтверждения
    disp.text_line("Del:Back    Esc:Menu", 84, YELLOW, BLACK)  # Подсказка возврата и выхода в меню
    disp.text_line(status, 108, CYAN, BLACK)  # Строка статуса последней команды


draw_ui()  # Выполняем первичную отрисовку интерфейса

while True:  # Основной цикл опроса клавиатуры
    res = kb.get_key()  # Получаем следующее нажатие клавиши
    if res:  # Если клавиша была нажата
        ch, key_code = res  # Распаковываем символ и код клавиши
        if key_code == 1:  # Если нажата клавиша Esc (выход)
            draw_ui("Exiting IR mode...")  # Показываем статус выхода из режима
            ir.deinit()  # Освобождаем аппаратный канал RMT 0
            gc.collect()  # Очищаем память перед возвратом
            break  # Выходим из цикла пульта
        elif key_code in PHILIPS_MONITOR_KEYS:  # Если клавиша есть в карте пульта
            name, addr, cmd = PHILIPS_MONITOR_KEYS[key_code]  # Берем имя, адрес и команду
            ir.send(addr, cmd)  # Отправляем ИК-команду на телевизор
            draw_ui(f"Sent: {name}")  # Обновляем строку статуса на экране
    time.sleep_ms(20)  # Пауза 20 мс между опросами
