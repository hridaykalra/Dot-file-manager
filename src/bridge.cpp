#include "bridge.h"

#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusInterface>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>
#include <QUrl>
#include <QUuid>

Bridge::Bridge(QObject *parent) : QObject(parent)
{
    connect(&m_process, &QProcess::finished, this, [this] { completed(); });
    connect(&m_process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error != QProcess::FailedToStart)
            return;
        finish();
        emit failed(tr("Could not start Python: %1").arg(m_process.errorString()));
    });
    connect(&m_watcher, &QFileSystemWatcher::fileChanged, this, &Bridge::reloadTheme);
    connect(&m_watcher, &QFileSystemWatcher::directoryChanged, this, &Bridge::reloadTheme);
    reloadTheme();
}

QString Bridge::home() const
{
    return qEnvironmentVariable("DOT_MANAGER_HOME", QDir::homePath());
}

QString Bridge::enginePath(const QString &binaryDirectory)
{
    const QDir location(binaryDirectory);
    for (const auto &relative : {QStringLiteral("../app/engine.py"),
                                 QStringLiteral("../share/dot-file-manager/app/engine.py")}) {
        const auto candidate = QDir::cleanPath(location.absoluteFilePath(relative));
        if (QFile::exists(candidate))
            return candidate;
    }
    return QStringLiteral("/usr/share/dot-file-manager/app/engine.py");
}

void Bridge::run(const QString &command, const QVariantMap &args)
{
    if (m_busy)
        return;
    m_command = command;
    m_busy = true;
    emit busyChanged();
    m_process.start("python3", {enginePath(QCoreApplication::applicationDirPath()), command, "--stdin"});
    m_process.write(QJsonDocument::fromVariant(args).toJson(QJsonDocument::Compact));
    m_process.closeWriteChannel();
}

void Bridge::finish()
{
    m_busy = false;
    emit busyChanged();
}

void Bridge::completed()
{
    const auto command = m_command;
    const auto output = m_process.readAllStandardOutput();
    const auto diagnostics = m_process.readAllStandardError();
    const auto payload = QJsonDocument::fromJson(output).object().toVariantMap();
    finish();
    if (!payload.value("ok").toBool()) {
        const auto message = payload.value("error").toString();
        emit failed(message.isEmpty() ? tr("Configuration worker stopped: %1")
                    .arg(QString::fromUtf8(diagnostics).trimmed().left(1600)) : message);
        return;
    }
    if (command == "overview") {
        m_overview = payload;
        emit overviewChanged();
    }
    emit result(command, payload);
    if (payload.value("refresh").toBool())
        run("overview");
}

void Bridge::reloadTheme()
{
    const QString state = qEnvironmentVariable("XDG_STATE_HOME", QDir::homePath() + "/.local/state");
    const QString base = qEnvironmentVariable("DOT_MANAGER_THEME_DIR", state + "/omarchy");
    const auto colors = base + "/current/theme/colors.toml";
    QFile file(colors);
    const QRegularExpression expression("(?m)^accent\\s*=\\s*[\"'](#[0-9a-fA-F]{6})[\"']");
    QString accent = "#b4a1ff";
    if (file.open(QIODevice::ReadOnly)) {
        auto match = expression.match(QString::fromUtf8(file.readAll()));
        if (match.hasMatch())
            accent = match.captured(1);
    }
    for (const auto &path : {base, base + "/current", colors}) {
        if (QFile::exists(path) && !m_watcher.files().contains(path) &&
            !m_watcher.directories().contains(path))
            m_watcher.addPath(path);
    }
    if (accent != m_accent) {
        m_accent = accent;
        emit accentChanged();
    }
}

void Bridge::pickFolder()
{
    auto bus = QDBusConnection::sessionBus();
    QDBusInterface portal("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                          "org.freedesktop.portal.FileChooser", bus);
    if (!portal.isValid()) {
        emit failed(tr("The desktop folder picker is unavailable. Enter the folder path directly."));
        return;
    }
    const QString token = "dotfiles_" + QUuid::createUuid().toString(QUuid::Id128);
    QString sender = bus.baseService().mid(1);
    sender.replace('.', '_');
    const QString request = "/org/freedesktop/portal/desktop/request/" + sender + "/" + token;
    const auto service = QStringLiteral("org.freedesktop.portal.Desktop");
    const auto interface = QStringLiteral("org.freedesktop.portal.Request");
    bus.connect(service, request, interface, "Response", this, SLOT(portalResponse(uint,QVariantMap)));
    const QVariantMap options{{"directory", true}, {"multiple", false}, {"handle_token", token}};
    auto *watcher = new QDBusPendingCallWatcher(portal.asyncCall("OpenFile", QString(), tr("Choose a folder"), options), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, bus, request, service, interface](QDBusPendingCallWatcher *call) mutable {
        const QDBusPendingReply<QDBusObjectPath> reply = *call;
        if (reply.isError()) {
            bus.disconnect(service, request, interface, "Response", this, SLOT(portalResponse(uint,QVariantMap)));
            emit failed(tr("Folder picker: %1").arg(reply.error().message()));
        } else if (reply.value().path() != request) {
            bus.disconnect(service, request, interface, "Response", this, SLOT(portalResponse(uint,QVariantMap)));
            bus.connect(service, reply.value().path(), interface, "Response", this, SLOT(portalResponse(uint,QVariantMap)));
        }
        call->deleteLater();
    });
}

void Bridge::portalResponse(uint code, const QVariantMap &result)
{
    if (code == 0) {
        const auto uris = result.value("uris").toStringList();
        if (!uris.isEmpty())
            emit folderPicked(QUrl(uris.first()).toLocalFile());
    }
}
