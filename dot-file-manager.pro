QT += core gui qml quick quickcontrols2 dbus
CONFIG += c++17 release
TARGET = dot-file-manager
TEMPLATE = app
HEADERS += src/bridge.h
SOURCES += src/main.cpp src/bridge.cpp
RESOURCES += src/resources.qrc
