import logging, sys, os

def get_logger(name):
    # Create logger
    logger = logging.getLogger(name)
    
    # Set Level (Default to DEBUG for troubleshooting)
    logger.setLevel(logging.DEBUG)
    
    # Check if handler exists to prevent duplicate logs
    if not logger.handlers:
        # Stream Handler (Stdout)
        handler = logging.StreamHandler(sys.stdout)
        
        # Detailed Format: Time - Name - Level - Message
        formatter = logging.Formatter('%(asctime)s - %(name)s - [%(levelname)s] - %(message)s')
        handler.setFormatter(formatter)
        
        logger.addHandler(handler)
        
    return logger
