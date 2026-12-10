#pragma once

#include <QFileSystemWatcher>
#include <QObject>
#include <QProcess>
#include <QVariantMap>
#include <QDBusObjectPath>

class Bridge : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool busy READ busy NOTIFY busyChanged)
    Q_PROPERTY(QVariantMap overview READ overview NOTIFY overviewChanged)
    Q_PROPERTY(QString systemAccent READ systemAccent NOTIFY accentChanged)

public:
    explicit Bridge(QObject *parent = nullptr);
    bool busy() const { return m_busy; }
    QVariantMap overview() const { return m_overview; }
    QString systemAccent() const { return m_accent; }
    static QString enginePath(const QString &binaryDirectory);
    Q_INVOKABLE void run(const QString &command, const QVariantMap &args = {});
    Q_INVOKABLE void pickFolder();
    Q_INVOKABLE QString home() const;

signals:
    void busyChanged();
    void overviewChanged();
    void accentChanged();
    void result(const QString &command, const QVariantMap &payload);
    void failed(const QString &reason);
    void folderPicked(const QString &folder);

private slots:
    void portalResponse(uint code, const QVariantMap &result);
    void reloadTheme();

private:
    void completed();
    void finish();
    QProcess m_process;
    QFileSystemWatcher m_watcher;
    QVariantMap m_overview;
    QString m_command;
    QString m_accent;
    bool m_busy = false;
};
