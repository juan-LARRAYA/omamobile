// SPDX-License-Identifier: MIT
#include "actionrunner.h"
#include <QDir>
#include <QHash>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMetaObject>
#include <QProcess>
#include <QProcessEnvironment>
#include <QRegularExpression>
#include <QTimer>

namespace {
// One row per backend tool: how many arguments it takes, how much of its stdout is read, and when it is killed.
// A page that needs more output or more time adds its own row (or a verb in slowVerbs) instead of a case in run().
struct ToolLimits {
    int maxArgs = 3;
    qsizetype maxOutput = 4096;    // bytes of stdout read; the rest is dropped
    int timeoutMs = 20000;         // killed after this
    QHash<QString, int> slowVerbs; // first argument -> its own timeout in ms
};

const QHash<QString, ToolLimits> &toolLimits() {
    static const QHash<QString, ToolLimits> table = {
        {"display", {}},
        {"charge", {}},
        {"accessibility", {}},
        // the Apps list can be up to 64 KiB (backends/apps.sh cuts it below that)
        {"apps", {2, 65536, 20000, {}}},
        {"services", {3, 4096, 50000, {}}}, // eight units to ask, and a start waits for its service
    };
    return table;
}
} // namespace

// finished() is always emitted from the event loop, never before run() has returned its id.
void ActionRunner::post(const QString &tool, const QVariantMap &result, int id) {
    QMetaObject::invokeMethod(this, [this, tool, result, id] { emit finished(tool, result, id); }, Qt::QueuedConnection);
}

int ActionRunner::run(const QString &tool, const QStringList &args) {
    static const QRegularExpression word("\\A[a-z0-9]{1,16}\\z");
    // an app's desktop ID (org.foo.Bar, foo-bar): no slash, no leading dot or dash, no ".." (the backend checks it again
    // and only matches it against the IDs it scans; it never builds a path from it)
    static const QRegularExpression appId("\\A[A-Za-z0-9][A-Za-z0-9._-]{0,127}\\z");
    const int id = ++m_next;
    auto fail = [this, &tool, id](const QString &why) { post(tool, {{"error", why}}, id); return id; };
    const auto row = toolLimits().constFind(tool);
    if (row == toolLimits().constEnd() || args.size() > row->maxArgs) return fail("unknown action");
    const ToolLimits &lim = *row;
    const int timeoutMs = args.isEmpty() ? lim.timeoutMs : lim.slowVerbs.value(args.first(), lim.timeoutMs);
    for (qsizetype i = 0; i < args.size(); ++i) {
        const QString &a = args.at(i);
        // apps: the verb is a word, the second argument a desktop ID
        const bool ok = (tool == "apps" && i == 1) ? appId.match(a).hasMatch() && !a.contains(QLatin1String("..")) : word.match(a).hasMatch();
        if (!ok) return fail("bad argument");
    }
    auto *p = new QProcess(this);
    // bash would run a startup file named by these
    auto env = QProcessEnvironment::systemEnvironment();
    env.remove("BASH_ENV");
    env.remove("ENV");
    p->setProcessEnvironment(env);
    p->setProgram("/usr/bin/bash");
    p->setArguments(QStringList{m_dir + "/" + tool + ".sh"} + args);
    const qsizetype maxOutput = lim.maxOutput;
    connect(p, &QProcess::finished, this, [this, p, tool, id, maxOutput](int code, QProcess::ExitStatus st) {
        const auto raw = p->readAllStandardOutput().left(maxOutput);
        p->readAllStandardError();
        auto obj = QJsonDocument::fromJson(raw).object();
        if (obj.isEmpty() || st != QProcess::NormalExit)
            obj = QJsonObject{{"error", QStringLiteral("the backend failed (exit %1)").arg(code)}};
        post(tool, obj.toVariantMap(), id);
        p->deleteLater();
    });
    connect(p, &QProcess::errorOccurred, this, [this, p, tool, id](QProcess::ProcessError e) {
        if (e == QProcess::FailedToStart) { post(tool, {{"error", "cannot start the backend"}}, id); p->deleteLater(); }
    });
    p->start();
    p->closeWriteChannel();
    QTimer::singleShot(timeoutMs, p, [p] { if (p->state() != QProcess::NotRunning) p->kill(); });
    return id;
}
