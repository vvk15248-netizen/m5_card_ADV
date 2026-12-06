from micropython import const  # Оптимизация констант в байт-коде
import time  # Модуль для задержек и таймаутов

_CMD_TIMEOUT = const(100)  # Таймаут ожидания ответа от SD-карты
_R1_IDLE_STATE = const(1 << 0)  # Флаг состояния ожидания (Idle)
_R1_ILLEGAL_COMMAND = const(1 << 2)  # Флаг неизвестной команды карты
_TOKEN_CMD25 = const(0xFC)  # Маркер начала многоблочной записи
_TOKEN_STOP_TRAN = const(0xFD)  # Маркер завершения многоблочной записи
_TOKEN_DATA = const(0xFE)  # Маркер начала пакета данных (512 байт)


class SDCard:  # Класс драйвера SD-карты поверх шины SPI
    def __init__(self, spi, cs, baudrate=1320000):  # Конструктор принимает шину SPI и пин CS
        self.spi = spi  # Сохраняем объект шины аппаратного SPI
        self.cs = cs  # Сохраняем пин выбора чипа CS
        self.baudrate = baudrate  # Запоминаем рабочую частоту шины SD-карты
        self.cmdbuf = bytearray(6)  # Буфер на 6 байт для команд SPI
        self.dummybuf = bytearray(512)  # Буфер заглушек для чтения секторов
        self.tokenbuf = bytearray(1)  # Однобайтовый буфер для чтения токенов
        for i in range(512):  # Заполняем буфер заглушек единицами (0xFF)
            self.dummybuf[i] = 0xFF  # Байт холостого тактирования шины
        self.dummybuf_memoryview = memoryview(self.dummybuf)  # Представление памяти без копирования
        self.init_card(baudrate)  # Запускаем последовательность инициализации карты

    def init_spi(self, baudrate):  # Настройка скорости шины SPI
        try:  # Пробуем стандартный вызов init
            master = self.spi.MASTER  # Получаем константу режима ведущего
        except AttributeError:  # Для современного API константа MASTER не нужна
            self.spi.init(baudrate=baudrate, phase=0, polarity=0)  # Задаем частоту и режим SPI
        else:  # Если используется аппаратный SPI старого API
            self.spi.init(master, baudrate=baudrate, phase=0, polarity=0)  # Задаем режим ведущего

    def init_card(self, baudrate):  # Полная процедура запуска SD-карты
        self.cs.init(self.cs.OUT, value=1)  # Переводим пин CS в выход с высоким уровнем
        self.init_spi(100000)  # Начинаем инициализацию на низкой частоте 100 кГц
        for i in range(16):  # Посылаем 128 холостых тактов на шину
            self.spi.write(b"\xff")  # Синхронизируем внутренний контроллер карты
        for _ in range(5):  # До 5 попыток сбросить карту в режим SPI (CMD0)
            if self.cmd(0, 0, 0x95) == _R1_IDLE_STATE:  # Отправляем CMD0 (GO_IDLE_STATE)
                break  # Карта перешла в состояние ожидания
        else:  # Если за 5 попыток ответа нет
            raise OSError("no SD card")  # Карта не обнаружена в слоте
        r = self.cmd(8, 0x01AA, 0x87, 4)  # Отправляем CMD8 для проверки версии карты (SDv2)
        if r == _R1_IDLE_STATE:  # Если карта поддерживает стандарт SDv2
            self.init_card_v2()  # Инициализируем как современную SDHC/SDXC карту
        elif r == (_R1_IDLE_STATE | _R1_ILLEGAL_COMMAND):  # Если CMD8 не поддерживается
            self.init_card_v1()  # Инициализируем как старую карту SDv1
        else:  # Неизвестный код ответа карты
            raise OSError("couldn't determine SD card version")  # Ошибка определения типа карты
        if self.cmd(9, 0, 0, 0, False) != 0:  # Отправляем CMD9 для чтения регистра CSD
            raise OSError("no response from SD card")  # Нет ответа при запросе параметров
        csd = bytearray(16)  # Буфер под 16 байт структуры CSD
        self.readinto(csd)  # Считываем данные об объеме карты
        if csd[0] & 0xC0 == 0x40:  # Проверяем формат CSD версии 2.0 (SDHC/SDXC)
            self.sectors = ((csd[8] << 8 | csd[9]) + 1) * 1024  # Вычисляем общее число секторов
        elif csd[0] & 0xC0 == 0x00:  # Проверяем формат CSD версии 1.0 (SDSC)
            c_size = (csd[6] & 0b11) << 10 | csd[7] << 2 | csd[8] >> 6  # Извлекаем размер блока
            c_size_mult = ((csd[9] & 0b11) << 1 | csd[10] >> 7)  # Извлекаем множитель размера
            self.sectors = (c_size + 1) * (2 ** (c_size_mult + 2))  # Вычисляем число секторов
        else:  # Неподдерживаемый формат регистра CSD
            raise OSError("SD card CSD format not supported")  # Ошибка формата карты
        if self.cmd(16, 512, 0) != 0:  # Устанавливаем размер сектора 512 байт (CMD16)
            raise OSError("can't set 512 block size")  # Ошибка установки размера блока
        self.init_spi(baudrate)  # Переключаем шину на рабочую высокую скорость

    def init_card_v1(self):  # Инициализация карт стандарта SDv1
        for i in range(_CMD_TIMEOUT):  # До 100 попыток выхода из режима ожидания
            time.sleep_ms(50)  # Пауза 50 мс между опросами готовности
            self.cmd(55, 0, 0)  # Отправляем префикс расширенной команды CMD55
            if self.cmd(41, 0, 0) == 0:  # Запускаем инициализацию ACMD41
                self.cdv = 512  # Адресация для SDv1 ведется в байтах (шаг 512)
                return  # Карта успешно инициализирована
        raise OSError("timeout waiting for v1 card")  # Таймаут инициализации SDv1

    def init_card_v2(self):  # Инициализация карт стандарта SDv2 / SDHC / SDXC
        for i in range(_CMD_TIMEOUT):  # До 100 попыток выхода из режима ожидания
            time.sleep_ms(50)  # Пауза 50 мс между опросами
            self.cmd(58, 0, 0, 4)  # Читаем регистр напряжения OCR (CMD58)
            self.cmd(55, 0, 0)  # Отправляем префикс расширенной команды CMD55
            if self.cmd(41, 0x40000000, 0) == 0:  # Запускаем ACMD41 с флагом HCS (высокая емкость)
                self.cmd(58, 0, 0, -4)  # Повторно читаем OCR для проверки бита CCS
                ocr = self.tokenbuf[0]  # Берем старший байт регистра OCR
                if not ocr & 0x40:  # Если бит CCS сброшен (обычная емкость)
                    self.cdv = 512  # Адресация в байтах (шаг 512)
                else:  # Если бит CCS установлен (карта SDHC/SDXC)
                    self.cdv = 1  # Блочная адресация (шаг 1 сектор)
                return  # Карта успешно инициализирована
        raise OSError("timeout waiting for v2 card")  # Таймаут инициализации SDv2

    def cmd(self, cmd, arg, crc, final=0, release=True, skip1=False):  # Отправка команды карте по SPI
        self.cs(0)  # Активируем выбор чипа (низкий уровень CS)
        buf = self.cmdbuf  # Берем подготовленный 6-байтовый буфер
        buf[0] = 0x40 | cmd  # Стартовый бит и номер команды
        buf[1] = arg >> 24  # Старший байт 32-битного аргумента
        buf[2] = arg >> 16  # Второй байт аргумента
        buf[3] = arg >> 8  # Третий байт аргумента
        buf[4] = arg  # Младший байт аргумента
        buf[5] = crc  # Контрольная сумма CRC7 и стоп-бит
        self.spi.write(buf)  # Передаем пакет команды на SD-карту
        if skip1:  # Если нужно пропустить первый мусорный байт (для CMD12)
            self.spi.readinto(self.tokenbuf, 0xFF)  # Считываем один пустой байт
        for i in range(_CMD_TIMEOUT):  # Ждем ответа R1 от карты
            self.spi.readinto(self.tokenbuf, 0xFF)  # Читаем очередной байт с шины
            response = self.tokenbuf[0]  # Извлекаем значение байта
            if not (response & 0x80):  # Если старший бит равен 0 — получен валидный ответ
                if final < 0:  # Если нужно прочитать доп. байты и сохранить первый
                    self.spi.readinto(self.tokenbuf, 0xFF)  # Читаем первый дополнительный байт
                    final = -1 - final  # Корректируем счетчик оставшихся байт
                for j in range(final):  # Дочитываем оставшиеся байты ответа
                    self.spi.write(b"\xff")  # Тактируем шину единицами
                if release:  # Если команду не нужно продолжать чтением данных
                    self.cs(1)  # Снимаем выбор чипа CS
                    self.spi.write(b"\xff")  # Посылаем 8 завершающих тактов
                return response  # Возвращаем код ответа R1
        self.cs(1)  # При таймауте снимаем выбор чипа CS
        self.spi.write(b"\xff")  # Завершаем тактирование шины
        return -1  # Возвращаем признак отсутствия ответа

    def readinto(self, buf):  # Чтение блока данных (512 или 16 байт) в буфер
        self.cs(0)  # Активируем выбор чипа CS
        for i in range(_CMD_TIMEOUT):  # Ждем токен начала данных (0xFE)
            self.spi.readinto(self.tokenbuf, 0xFF)  # Читаем байт статуса
            if self.tokenbuf[0] == _TOKEN_DATA:  # Если получен маркер 0xFE
                break  # Переходим к чтению полезных данных
            time.sleep_ms(1)  # Короткая пауза 1 мс
        else:  # Если маркер данных не пришел
            self.cs(1)  # Отключаем чип CS
            raise OSError("timeout waiting for response")  # Ошибка таймаута чтения
        mv = self.dummybuf_memoryview  # Ссылка на буфер 0xFF для тактирования
        if len(buf) != len(mv):  # Если размер буфера отличается от 512 байт
            mv = mv[:len(buf)]  # Обрезаем представление под нужную длину
        self.spi.write_readinto(mv, buf)  # Одновременно шлем 0xFF и читаем данные в buf
        self.spi.write(b"\xff")  # Пропускаем первый байт контрольной суммы CRC16
        self.spi.write(b"\xff")  # Пропускаем второй байт контрольной суммы CRC16
        self.cs(1)  # Отключаем выбор чипа CS
        self.spi.write(b"\xff")  # Посылаем 8 завершающих тактов

    def write(self, token, buf):  # Запись одного сектора (512 байт) на карту
        self.cs(0)  # Активируем выбор чипа CS
        self.spi.read(1, token)  # Отправляем стартовый токен пакета
        self.spi.write(buf)  # Передаем 512 байт данных сектора
        self.spi.write(b"\xff")  # Отправляем фиктивный первый байт CRC16
        self.spi.write(b"\xff")  # Отправляем фиктивный второй байт CRC16
        if (self.spi.read(1, 0xFF)[0] & 0x1F) != 0x05:  # Проверяем токен подтверждения приема (0x05)
            self.cs(1)  # При ошибке отключаем CS
            self.spi.write(b"\xff")  # Завершаем тактирование
            return  # Прерываем запись
        while self.spi.read(1, 0xFF)[0] == 0:  # Ждем, пока карта освободит линию (выйдет из busy)
            pass  # Ожидаем окончания внутренней записи во флеш карты
        self.cs(1)  # Отключаем выбор чипа CS
        self.spi.write(b"\xff")  # Посылаем 8 завершающих тактов

    def write_token(self, token):  # Отправка одиночного управляющего токена (стоп записи)
        self.cs(0)  # Активируем выбор чипа CS
        self.spi.read(1, token)  # Передаем байт токена
        self.spi.write(b"\xff")  # Посылаем холостой байт
        while self.spi.read(1, 0xFF)[0] == 0x00:  # Ждем завершения внутренней операции карты
            pass  # Ожидаем снятия сигнала занятости
        self.cs(1)  # Отключаем выбор чипа CS
        self.spi.write(b"\xff")  # Завершаем тактирование

    def readblocks(self, block_num, buf):  # Стандартный метод VFS для чтения секторов
        import sys  # Проверяем, инициализирован ли дисплей
        hw_mod = sys.modules.get('hw')  # Получаем ссылку на модуль hw
        if hasattr(hw_mod, 'disp'):  # Если дисплей уже полностью инициализирован
            hw_mod.disp.spi.deinit()  # Временно освобождаем SPI(1) экрана
        try:  # Защищаем гарантированный возврат шины дисплея
            self.init_spi(self.baudrate)  # Восстанавливаем пины и частоту контроллера SPI(2)
            nblocks = len(buf) // 512  # Вычисляем количество секторов по 512 байт
            assert nblocks and not len(buf) % 512, "Buffer length is invalid"  # Проверка кратности буфера
            if nblocks == 1:  # Если читаем один сектор
                if self.cmd(17, block_num * self.cdv, 0, release=False) != 0:  # Первая попытка CMD17
                    self.cs(1)  # Снимаем выбор чипа перед сбросом
                    self.init_card(self.baudrate)  # Повторно инициализируем SD-карту в режим SPI
                    if self.cmd(17, block_num * self.cdv, 0, release=False) != 0:  # Повторная попытка CMD17
                        self.cs(1)  # При повторной ошибке отключаем CS
                        raise OSError(5)  # Генерируем ошибку ввода-вывода EIO
                self.readinto(buf)  # Считываем один сектор в буфер
            else:  # Если читаем несколько секторов подряд
                if self.cmd(18, block_num * self.cdv, 0, release=False) != 0:  # Первая попытка CMD18
                    self.cs(1)  # Снимаем выбор чипа перед сбросом
                    self.init_card(self.baudrate)  # Повторно инициализируем SD-карту в режим SPI
                    if self.cmd(18, block_num * self.cdv, 0, release=False) != 0:  # Повторная попытка CMD18
                        self.cs(1)  # При повторной ошибке отключаем CS
                        raise OSError(5)  # Генерируем ошибку EIO
                offset = 0  # Смещение в целевом буфере
                mv = memoryview(buf)  # Представление буфера без копирования
                while nblocks:  # Проходим по всем запрашиваемым секторам
                    self.readinto(mv[offset : offset + 512])  # Читаем очередной сектор
                    offset += 512  # Сдвигаем указатель на 512 байт
                    nblocks -= 1  # Уменьшаем счетчик оставшихся секторов
                if self.cmd(12, 0, 0xFF, skip1=True):  # Команда CMD12 (STOP_TRANSMISSION)
                    raise OSError(5)  # Генерируем ошибку EIO при сбое остановки
        finally:  # Всегда возвращаем SPI(1) дисплею после чтения
            if hasattr(hw_mod, 'disp'):  # Если дисплей был активен
                from machine import SPI, Pin  # Импорт классов шины SPI
                hw_mod.disp.spi = SPI(1, baudrate=40000000, polarity=0, phase=0, sck=Pin(36), mosi=Pin(35), miso=None)

    def writeblocks(self, block_num, buf):  # Стандартный метод VFS для записи секторов
        import sys  # Проверяем, инициализирован ли дисплей
        hw_mod = sys.modules.get('hw')  # Получаем ссылку на модуль hw
        if hasattr(hw_mod, 'disp'):  # Если дисплей уже запущен
            hw_mod.disp.spi.deinit()  # Временно освобождаем SPI(1) экрана
        try:  # Защищаем гарантированный возврат шины дисплея
            self.init_spi(self.baudrate)
            nblocks, err = divmod(len(buf), 512)  # Вычисляем число секторов и остаток
            assert nblocks and not err, "Buffer length is invalid"  # Проверяем кратность 512 байтам
            if nblocks == 1:  # Если записываем один сектор
                if self.cmd(24, block_num * self.cdv, 0) != 0:  # Команда CMD24 (WRITE_BLOCK)
                    raise OSError(5)  # Генерируем ошибку EIO
                self.write(_TOKEN_DATA, buf)  # Записываем 512 байт данных
            else:  # Если записываем несколько секторов подряд
                if self.cmd(25, block_num * self.cdv, 0) != 0:  # Команда CMD25 (WRITE_MULTIPLE_BLOCK)
                    raise OSError(5)  # Генерируем ошибку EIO
                offset = 0  # Смещение в исходном буфере
                mv = memoryview(buf)  # Представление буфера без копирования
                while nblocks:  # Проходим по всем секторам для записи
                    self.write(_TOKEN_CMD25, mv[offset: offset + 512])  # Записываем очередной блок
                    offset += 512  # Сдвигаем указатель на 512 байт
                    nblocks -= 1  # Уменьшаем счетчик блоков
                self.write_token(_TOKEN_STOP_TRAN)  # Отправляем маркер завершения многоблочной записи
        finally:  # Всегда возвращаем SPI(1) дисплею после записи
            if hasattr(hw_mod, 'disp'):  # Если дисплей был активен
                from machine import SPI, Pin  # Импорт классов шины SPI
                hw_mod.disp.spi = SPI(1, baudrate=40000000, polarity=0, phase=0, sck=Pin(36), mosi=Pin(35),
                                      miso=None)

    def ioctl(self, op, arg):  # Управляющий интерфейс блочного устройства для VFS
        if op == 4:  # Запрос общего количества секторов (BP_IOCTL_SEC_COUNT)
            return self.sectors  # Возвращаем число секторов карты
        if op == 5:  # Запрос размера одного сектора (BP_IOCTL_SEC_SIZE)
            return 512  # Стандартный размер сектора 512 байт


