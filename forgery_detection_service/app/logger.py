import logging, sys
def get_logger(name):
    l=logging.getLogger(name); l.setLevel(logging.INFO); h=logging.StreamHandler(sys.stdout); h.setFormatter(logging.Formatter('%(asctime)s-%(name)s-%(message)s')); l.addHandler(h); return l
