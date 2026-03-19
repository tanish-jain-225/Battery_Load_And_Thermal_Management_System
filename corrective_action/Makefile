CC = gcc
CFLAGS = -Wall -Wextra -O2
TARGET = actuator_controller
SRC = actuator_controller.c

PKG_CONFIG ?= pkg-config
MONGO_CFLAGS := $(shell $(PKG_CONFIG) --cflags libmongoc-1.0 libbson-1.0)
MONGO_LIBS := $(shell $(PKG_CONFIG) --libs libmongoc-1.0 libbson-1.0)

all: $(TARGET)

$(TARGET): $(SRC)
	$(CC) $(CFLAGS) $(MONGO_CFLAGS) -o $(TARGET) $(SRC) $(MONGO_LIBS)

clean:
	rm -f $(TARGET)
