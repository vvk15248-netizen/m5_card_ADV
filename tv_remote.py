import gc  # Модуль сборщика мусора для очистки оперативной памяти
import time  # Модуль для работы со временем и задержками
from display import Display, BLACK, GREEN, CYAN, YELLOW  # Импортируем драйвер дисплея и цвета из display.py
from keyboard import Keyboard  # Импортируем драйвер клавиатуры из keyboard.py
from ir import PhilipsIR, PHILIPS_MONITOR_KEYS  # Импортируем наш ИК-драйвер и карту кнопок из ir.py

def run(lcd=None, kb=None):  # Главная функция режима пульта (принимает готовые объекты или создает свои)
    gc.collect()  # Очищаем оперативную память перед запуском режима
    if lcd is None:  # Если дисплей не передан из лаунчера
        lcd = Display()  # Создаем экземпляр драйвера дисплея
    if kb is None:  # Если клавиатура не передана из лаунчера
        kb = Keyboard()  # Создаем экземпляр драйвера клавиатуры

    ir = PhilipsIR(pin_num=44)  # Инициализируем ИК-передатчик на встроенном диоде GPIO 44

    def draw_ui(status="Ready (Esc = Exit)"):  # Внутренняя функция отрисовки интерфейса пульта
        lcd.clear(BLACK)  # Очищаем весь экран черным цветом
        lcd.text_line("Mode: Philips TV Remote", 0, CYAN, BLACK)  # Заголовок режима вверху экрана (Y=0)
        lcd.text_line("p:Power  s:Source  o:Opts", 24, GREEN, BLACK)  # Питание, выбор входа и опции (Y=24)
        lcd.text_line("+/-:Vol   m:Mute", 44, GREEN, BLACK)  # Управление громкостью и звуком (Y=44)
        lcd.text_line("Arrows:Nav  Enter:OK", 64, GREEN, BLACK)  # Навигация по меню телевизора (Y=64)
        lcd.text_line("Del:Back    Esc:Menu", 84, YELLOW, BLACK)  # Возврат назад и выход в общий лаунчер (Y=84)
        lcd.text_line(status, 108, CYAN, BLACK)  # Строка статуса последней команды внизу экрана (Y=108)

    draw_ui()  # Первичная отрисовка интерфейса пульта

    while True:  # Основной цикл опроса клавиатуры
        res = kb.get_key()  # Получаем следующее нажатие клавиши
        if res:  # Если клавиша нажата
            ch, key_code = res  # Распаковываем символ и точный код клавиши
            if key_code == 1:  # Если нажата клавиша Esc (код 1)
                draw_ui("Exiting IR mode...")  # Показываем сообщение о выходе
                ir.deinit()  # Освобождаем аппаратный канал RMT 0
                gc.collect()  # Очищаем память
                break  # Выходим из режима пульта
            elif key_code in PHILIPS_MONITOR_KEYS:  # Если нажатая клавиша есть в словаре пульта
                name, addr, cmd = PHILIPS_MONITOR_KEYS[key_code]  # Получаем название кнопки, адрес и код команды
                ir.send(addr, cmd)  # Отправляем одиночный ИК-сигнал на телевизор
                draw_ui(f"Sent: {name}")  # Обновляем строку статуса на экране
        time.sleep_ms(20)  # Пауза 20 мс между опросами клавиатуры

if __name__ == "__main__":  # Если файл tv_remote.py запущен напрямую как основной скрипт
    run()  # Запускаем режим пульта