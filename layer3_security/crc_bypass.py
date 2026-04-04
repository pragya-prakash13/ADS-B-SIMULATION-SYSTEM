from layer1_rf.message_generator import encode_crc

def tamper_and_recompute_crc(bits: list, tamper_position: int,
                               new_value: int) -> list:
    """
    Demonstrates that an attacker who knows CRC-24 can modify
    payload bits and recompute a valid CRC — no authentication.
    """
    tampered = bits[:tamper_position] + [new_value] + bits[tamper_position + 1:]
    data_bits = tampered[:88]  # first 88 bits
    new_crc = encode_crc(data_bits)
    return data_bits + new_crc

def validate_crc(bits: list) -> bool:
    data_bits = bits[:88]
    received_crc = bits[88:112]
    computed_crc = encode_crc(data_bits)
    return received_crc == computed_crc