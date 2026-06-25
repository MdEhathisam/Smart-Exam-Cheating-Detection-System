import random

otp_store = {}

def generate_otp(mobile):
    otp = random.randint(100000,999999)
    otp_store[mobile] = otp
    return otp

def verify_otp(mobile, entered):
    return otp_store.get(mobile) == int(entered)
