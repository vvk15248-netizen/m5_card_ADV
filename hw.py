import gc  # Сборщик мусора для контроля памяти
import display  # Драйвер IPS-экрана ST7789V2
from keyboard import Keyboard  # Драйвер клавиатуры TCA8418

gc.collect()  # Очищаем ОЗУ перед выделением буфера экрана
disp = display.Display()  # Единый экземпляр дисплея на весь проект
kb = Keyboard()  # Единый экземпляр клавиатуры на весь проект
