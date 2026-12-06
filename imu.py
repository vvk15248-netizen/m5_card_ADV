import time  # Модуль для работы со временем и задержками
from machine import Pin, SoftI2C  # Классы для управления пинами и шиной I2C
import bmi270  # Однофайловый драйвер датчика Bosch BMI270

class CardputerIMU:  # Класс-обертка для удобной работы с 6-осевым датчиком BMI270 на Cardputer-Adv
    def __init__(self, i2c=None, addr=0x69):  # Конструктор; на Cardputer-Adv v0.2 чип BMI270 сидит на адресе 0x69
        if i2c is None:  # Если готовая шина I2C не передана из keyboard.py
            self.i2c = SoftI2C(scl=Pin(9), sda=Pin(8), freq=400000)  # Создаем шину I2C на пинах SDA=8, SCL=9
        else:  # Если шина уже открыта объектом клавиатуры
            self.i2c = i2c  # Переиспользуем существующую шину, чтобы избежать конфликтов

        self.addr = addr  # Сохраняем аппаратный адрес датчика (0x69)
        # Инициализируем драйвер BMI270 (он автоматически загружает 8 КБ конфигурации в чип)
        self.sensor = bmi270.BMI270(self.i2c, address=self.addr)

        # Переменные для хранения калибровочного смещения нуля гироскопа в покое
        self.gx_offset = 0.0  # Нулевой дрейф гироскопа по оси X
        self.gy_offset = 0.0  # Нулевой дрейф гироскопа по оси Y
        self.gz_offset = 0.0  # Нулевой дрейф гироскопа по оси Z

    def _call_sensor(self, names):  # Вспомогательный метод: ищет рабочий метод/свойство в драйвере и возвращает кортеж
        for name in names:  # Перебираем список возможных названий методов в драйвере
            if hasattr(self.sensor, name):  # Проверяем, есть ли такое имя в объекте self.sensor
                attr = getattr(self.sensor, name)  # Получаем сам атрибут или метод
                res = attr() if callable(attr) else attr  # Если это метод — вызываем со скобками (), иначе берем значение
                if isinstance(res, (tuple, list)) and len(res) >= 3:  # Убеждаемся, что вернулся список/кортеж из 3 осей (X, Y, Z)
                    return res[0], res[1], res[2]  # Возвращаем три координаты (X, Y, Z)
        # Если ни одно имя не подошло, выводим список всех доступных методов драйвера для диагностики
        raise AttributeError("Available methods: " + str([m for m in dir(self.sensor) if not m.startswith('_')]))

    def calibrate_gyro(self, samples=50):  # Калибровка нуля гироскопа (устройство должно лежать неподвижно)
        sx = 0.0  # Накопитель суммы показаний по оси X
        sy = 0.0  # Накопитель суммы показаний по оси Y
        sz = 0.0  # Накопитель суммы показаний по оси Z
        for _ in range(samples):  # Делаем серию из 50 замеров
            gx, gy, gz = self.read_gyro_raw()  # Считываем сырую угловую скорость
            sx += gx  # Суммируем ось X
            sy += gy  # Суммируем ось Y
            sz += gz  # Суммируем ось Z
            time.sleep_ms(10)  # Пауза 10 мс между замерами
        self.gx_offset = sx / samples  # Вычисляем среднее смещение нуля по X
        self.gy_offset = sy / samples  # Вычисляем среднее смещение нуля по Y
        self.gz_offset = sz / samples  # Вычисляем среднее смещение нуля по Z

    def read_accel(self):  # Метод чтения линейного ускорения и наклона по трем осям
        return self._call_sensor(('accel', 'acceleration', 'read_accel', 'get_accel'))  # Ищем и вызываем метод акселерометра

    def read_gyro_raw(self):  # Метод чтения некалиброванной (сырой) угловой скорости гироскопа
        return self._call_sensor(('gyro', 'gyroscope', 'read_gyro', 'get_gyro'))  # Ищем и вызываем метод гироскопа

    def read_gyro(self):  # Метод чтения угловой скорости поворота с вычетом калибровочного нуля
        gx, gy, gz = self.read_gyro_raw()  # Получаем сырые значения угловой скорости
        return gx - self.gx_offset, gy - self.gy_offset, gz - self.gz_offset  # Возвращаем откалиброванные значения