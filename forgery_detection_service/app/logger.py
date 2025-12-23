import logging
import os
import sys

# Map custom L4 concept to Python Logging
# L4 = DEBUG (Detailed Trace)
LOG_LEVEL_MAP = {
    "1": logging.ERROR,
    "2": logging.WARNING,
    "3": logging.INFO,
    "4": logging.DEBUG 
}

target_level = LOG_LEVEL_MAP.get(os.getenv("LOG_LEVEL", "4"), logging.DEBUG)

logging.basicConfig(
    level=target_level,
    format='%(asctime)s - [%(levelname)s] - [%(name)s] - %(message)s',
    datefmt='%H:%M:%S',
    stream=sys.stdout
)

def get_logger(name):
    return logging.getLogger(name)
