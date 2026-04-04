import numpy as np
import random

def encode_crc(data_bits: list) -> list:
    """CRC-24 as used in Mode S"""
    generator = 0xFFF409
    crc = 0
    for bit in data_bits:
        crc ^= (bit << 23)
        for _ in range(8):
            if crc & 0x800000:
                crc = (crc << 1) ^ generator
            else:
                crc <<= 1
    return [(crc >> (23 - i)) & 1 for i in range(24)]

def generate_adsb_message(icao: str = None, altitude_ft: int = 35000,
                           lat: float = 40.0, lon: float = -74.0,
                           velocity_kts: int = 450) -> dict:
    """
    Builds a realistic 112-bit ADS-B (Mode S Extended Squitter) message.
    Structure: 8-bit DF | 24-bit ICAO | 56-bit ME | 24-bit CRC
    """
    if icao is None:
        icao = f"{random.randint(0, 0xFFFFFF):06X}"
    
    # Downlink Format 17 = ADS-B
    df = 17
    df_bits = [(df >> (7 - i)) & 1 for i in range(8)]
    
    # ICAO address
    icao_int = int(icao, 16)
    icao_bits = [(icao_int >> (23 - i)) & 1 for i in range(24)]
    
    # Message type code 11 = airborne position
    tc = 11
    altitude_encoded = int((altitude_ft + 1000) / 25)
    me_int = (tc << 51) | (altitude_encoded << 36)  # simplified
    me_bits = [(me_int >> (55 - i)) & 1 for i in range(56)]
    
    data_bits = df_bits + icao_bits + me_bits
    crc_bits = encode_crc(data_bits)
    
    full_message = data_bits + crc_bits  # 112 bits total
    
    return {
        "icao": icao,
        "bits": full_message,
        "altitude_ft": altitude_ft,
        "lat": lat,
        "lon": lon,
        "velocity_kts": velocity_kts,
        "df": df
    }