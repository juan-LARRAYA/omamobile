// SPDX-License-Identifier: MIT
pragma Singleton
import QtQuick

// Omarchy's in-process IPC: runs nothing (as without a handler) until a test
// sets `runs`, and records the calls it ran.
QtObject {
  property bool runs: false
  property var calls: []
  function call(target, method, args) {
    if (!runs) return { ran: false }
    calls = calls.concat([[target, method].concat(args)])
    return { ran: true, output: "ok" }
  }
}
