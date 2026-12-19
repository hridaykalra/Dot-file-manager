#include "bridge.h"

#include <QDir>
#include <QFile>
#include <QImage>
#include <QGuiApplication>
#include <QJSValue>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickItem>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QTimer>

#include <unistd.h>
#include <vector>

int main(int argc, char **argv)
{
    const bool smoke = argc > 2 && QByteArray(argv[1]) == "--smoke";
    if (smoke && (!qEnvironmentVariableIsSet("DOT_MANAGER_HOME") || !qEnvironmentVariableIsSet("DOT_MANAGER_DATA")
                  || !qEnvironmentVariableIsSet("DOT_MANAGER_LEGACY"))) {
        qCritical("Smoke runs require explicit fixture directories");
        return 4;
    }
    // The headless entry point uses the same worker and protocol as the window.
    if (argc > 1 && QByteArray(argv[1]) != "open" && QByteArray(argv[1]) != "--smoke") {
        QCoreApplication cli(argc, argv);
        QByteArray worker = QFile::encodeName(Bridge::enginePath(cli.applicationDirPath()));
        QByteArray program = "python3";
        std::vector<char *> args{program.data(), worker.data()};
        for (int i = 1; i < argc; ++i)
            args.push_back(argv[i]);
        args.push_back(nullptr);
        execvp(program.constData(), args.data());
        qCritical("Could not run the configuration worker");
        return 1;
    }

    QGuiApplication app(argc, argv);
    app.setApplicationName("Dot File Manager");
    app.setDesktopFileName("dot-file-manager");
    app.setApplicationVersion("1.1.0");
    QQuickStyle::setStyle("Basic");
    Bridge bridge;
    QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty("backend", &bridge);
    engine.load(QUrl("qrc:/Main.qml"));
    if (engine.rootObjects().isEmpty())
        return 1;

    const auto args = app.arguments();
    if (smoke) {
        auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().first());
        const QDir target(args[2]);
        auto *timer = new QTimer(window);
        timer->setInterval(450);
        int step = 0;
        const auto directProfile = qEnvironmentVariable("DOT_MANAGER_SMOKE_DIRECT_PROFILE");
        const auto returnProfile = qEnvironmentVariable("DOT_MANAGER_SMOKE_RETURN_PROFILE");
        const bool checkPlugins = qEnvironmentVariableIsSet("DOT_MANAGER_SMOKE_PLUGINS");
        QObject::connect(timer, &QTimer::timeout, window, [window, target, &app, &bridge, step, directProfile, returnProfile, checkPlugins]() mutable {
            if (bridge.busy())
                return;
            const auto isOpen = [window](const QString &name) {
                auto *item = window->findChild<QObject *>(name);
                return item && item->property("opened").toBool();
            };
            const auto save = [window, target](const QString &name) {
                return window->grabWindow().save(target.filePath(name + ".png"));
            };
            const auto click = [window](const QString &name) {
                auto *item = window->findChild<QObject *>(name);
                if (!item) {
                    auto items = window->contentItem()->childItems();
                    while (!items.isEmpty()) {
                        auto *child = items.takeLast();
                        if (child->objectName() == name) {
                            item = child;
                            break;
                        }
                        items.append(child->childItems());
                    }
                }
                return item && item->property("enabled").toBool() && QMetaObject::invokeMethod(item, "click");
            };
            bool succeeded = !isOpen("error-dialog");
            if (step < 5) {
                succeeded &= save(QString::number(step));
                if (step < 4)
                    window->setProperty("page", step + 1);
            } else if (step == 5) {
                window->resize(860, 610);
                window->setProperty("page", 0);
            } else if (step == 6) {
                succeeded &= save("compact");
                window->resize(1190, 820);
                window->setProperty("profileId", qEnvironmentVariable("DOT_MANAGER_SMOKE_PROFILE"));
                window->setProperty("page", 1);
            } else if (step == 7) {
                succeeded &= click("profile-switch-button");
            } else if (step == 8) {
                auto *inspector = window->findChild<QObject *>("inspector");
                succeeded &= isOpen("inspector") && inspector
                    && QMetaObject::invokeMethod(inspector, "selectAllChanges") && click("apply-button");
            } else if (step == 9) {
                succeeded &= isOpen("confirmation") && click("confirm-button");
            } else if (step == 10) {
                QFile switched(bridge.home() + "/.config/hypr/desktop.lua");
                succeeded &= !isOpen("inspector") && !isOpen("confirmation")
                    && bridge.overview().value("active").toString() == qEnvironmentVariable("DOT_MANAGER_SMOKE_PROFILE")
                    && switched.open(QIODevice::ReadOnly) && switched.readAll() == "return { gaps_in = 9 }\n";
                window->setProperty("page", 3);
                auto *backupsPage = window->findChild<QObject *>("backup-page");
                const auto backups = bridge.overview().value("backups").toList();
                for (const auto &entry : backups) {
                    const auto backup = entry.toMap();
                    if (backup.value("automatic").toBool() && backupsPage) {
                        backupsPage->setProperty("selectedId", backup.value("id"));
                        break;
                    }
                }
            } else if (step == 11) {
                succeeded &= click("restore-button");
            } else if (step == 12) {
                succeeded &= isOpen("inspector") && click("select-all-restore") && click("apply-button");
            } else if (step == 13) {
                succeeded &= isOpen("confirmation") && click("confirm-button");
            } else if (step == 14) {
                succeeded &= !isOpen("inspector") && window->property("toastText").toString().contains("Restored");
                window->setProperty("page", 2);
            } else if (step == 15) {
                auto *configsPage = window->findChild<QObject *>("configuration-page");
                const auto rows = window->property("configRows");
                const auto configs = rows.canConvert<QVariantList>() ? rows.toList()
                                     : rows.value<QJSValue>().toVariant().toList();
                bool selected = false;
                for (const auto &entry : configs) {
                    const auto file = entry.toMap();
                    if (file.value("path") == ".config/hypr/desktop.lua" && configsPage) {
                        selected = configsPage->setProperty("selected", file);
                        break;
                    }
                }
                succeeded = succeeded && selected && click("config-edit-button");
            } else if (step == 16) {
                auto *contents = window->findChild<QObject *>("config-editor-contents");
                const auto text = contents ? contents->property("text").toString() : QString();
                succeeded &= isOpen("config-editor") && text == "return { gaps_in = 6 }\n";
                if (succeeded) {
                    contents->setProperty("text", QStringLiteral("return { gaps_in = 7 }\n"));
                    succeeded &= save("config-editor") && click("config-save-button");
                } else {
                    qCritical("Editor failed to open with fixture text (open=%d, expected 23 characters, got %lld)",
                              isOpen("config-editor"), static_cast<long long>(text.size()));
                }
            } else if (step == 17) {
                succeeded &= !isOpen("config-editor") && window->property("toastText").toString().contains("Edited");
                if (directProfile.isEmpty()) {
                    if (succeeded)
                        app.quit();
                } else {
                    window->setProperty("profileId", directProfile);
                    window->setProperty("page", 1);
                }
            } else if (step == 18) {
                succeeded &= click("profile-actions-button");
            } else if (step == 19) {
                succeeded &= isOpen("profile-actions-menu") && window->findChild<QObject *>("profile-inspect-item")
                    && click("preview-button");
            } else if (step == 20) {
                auto *inspector = window->findChild<QObject *>("inspector");
                succeeded &= isOpen("inspector") && bridge.overview().value("active").toString() != directProfile
                    && QMetaObject::invokeMethod(inspector, "inspectFirstChange");
            } else if (step == 21) {
                auto *inspector = window->findChild<QObject *>("inspector");
                succeeded &= isOpen("inspector") && save("preview") && QMetaObject::invokeMethod(inspector, "close");
                window->setProperty("profileId", bridge.overview().value("active"));
            } else if (step == 22) {
                succeeded &= !isOpen("inspector") && click("library-switch-" + directProfile);
            } else if (step == 23) {
                auto *inspector = window->findChild<QObject *>("inspector");
                succeeded &= isOpen("inspector") && inspector
                    && QMetaObject::invokeMethod(inspector, "selectAllChanges") && click("apply-button");
            } else if (step == 24) {
                succeeded &= isOpen("confirmation") && click("confirm-button");
            } else if (step == 25) {
                succeeded &= !isOpen("inspector") && !isOpen("confirmation")
                    && bridge.overview().value("active").toString() == directProfile
                    && window->property("profileId").toString() == directProfile;
                if (succeeded && returnProfile.isEmpty())
                    app.quit();
            } else if (step == 26) {
                succeeded &= click("library-switch-" + returnProfile);
            } else if (step == 27) {
                auto *inspector = window->findChild<QObject *>("inspector");
                succeeded &= isOpen("inspector") && inspector
                    && QMetaObject::invokeMethod(inspector, "selectAllChanges") && click("apply-button");
            } else if (step == 28) {
                succeeded &= isOpen("confirmation") && click("confirm-button");
            } else if (step == 29) {
                QFile content(bridge.home() + "/.config/hypr/desktop.lua");
                succeeded &= !isOpen("inspector") && !isOpen("confirmation")
                    && bridge.overview().value("active").toString() == returnProfile
                    && content.open(QIODevice::ReadOnly) && content.readAll() == "return { gaps_in = 7 }\n";
                if (succeeded && !checkPlugins)
                    app.quit();
                window->setProperty("profileId", directProfile);
            } else if (step == 30) {
                succeeded &= click("profile-plugin-button");
            } else if (step == 31) {
                succeeded &= isOpen("plugin-dialog") && save("plugins") && click("plugin:smoke.provider");
            } else if (step == 32) {
                succeeded &= isOpen("plugin-dependencies") && save("plugin-dependencies")
                    && click("plugin-cancel-dependencies");
            } else if (step == 33) {
                succeeded &= !isOpen("plugin-dependencies") && click("plugin:smoke.provider");
            } else if (step == 34) {
                succeeded &= isOpen("plugin-dependencies") && click("plugin-confirm-dependencies");
            } else if (step == 35) {
                succeeded &= !isOpen("plugin-dependencies") && click("widgets-tab") && save("widgets");
            } else if (step == 36) {
                succeeded &= click("restore-component-defaults");
            } else if (step == 37) {
                succeeded &= isOpen("plugin-dependencies") && save("restore-widget-defaults")
                    && click("plugin-confirm-dependencies");
            } else if (step == 38) {
                succeeded &= !isOpen("plugin-dependencies")
                    && window->property("toastText").toString().contains("Restored widget defaults");
                if (succeeded)
                    app.quit();
            }
            if (!succeeded) {
                qCritical("UI smoke test failed at step %d", step);
                app.exit(2);
            }
            ++step;
        });
        timer->start();
        QTimer::singleShot(20000, &app, [&app] { app.exit(3); });
    }

    return app.exec();
}
