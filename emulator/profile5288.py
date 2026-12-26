"""Evidence-based 5288 configuration. This does not execute ROS or emulate IPL."""
from dataclasses import dataclass

RAM_KIB = (32, 64, 96, 128, 160, 224, 288)
RAM_DIP = {'A': '11010111', 'B': '11100111', 'C': '11110111'}


@dataclass(frozen=True)
class Profile5288:
    main_storage_kib: int = 224
    main_storage_confirmed: bool = False
    main_mpus: int = 2
    feature_mpu_confirmed: bool = False
    terminal_count: int = 1
    terminal_type: str = '5281'
    kd_storage_kib: int = 5
    kd_mpu: str = '6043849'
    kd_3270: bool = False
    diskette_address: int = 0x4000
    drive: str = '51TD-53'
    media: tuple = ('1', '2', '2D')
    encoding: tuple = ('FM', 'MFM')
    fixed_address: int = 0x4400
    fixed_geometry: tuple = (306, 4, 32, 256)  # capture, cylinders/heads/sectors/bytes
    printer: str = '5256'
    printer_mpu: str = '6044154'
    twinax_ports: int = 1
    eia_adapter: str = '5864668'
    comm_mpu: str | None = None
    comm_3270: bool | None = None
    protocol: str | None = None
    elapsed_time_counter: bool | None = None

    def __post_init__(self):
        if self.main_storage_kib not in RAM_KIB or self.main_mpus not in (1, 2):
            raise ValueError('Unsupported memory or MPU configuration')
        if self.diskette_address == self.fixed_address:
            raise ValueError('Device address collision')


def decode_status(row, code):
    """SY31-0600-1 §931. Decode zr or zrxx, leaving reserved rows alone."""
    if row not in (2, 4, 6, 8, 9):
        raise ValueError('Not an MPU row')
    if len(code) != (2 if row == 2 else 4) or any(c not in '0123456789ABCDEF' for c in code):
        raise ValueError('Invalid status code')
    if int(code, 16) == 0:
        return None
    return (int(code[0], 16), int(code[1], 16), None if row == 2 else int(code[2:], 16))
