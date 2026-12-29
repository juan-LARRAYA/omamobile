# SPDX-License-Identifier: MIT
# shellcheck shell=sh
# Insert in the retention fixture's /init after disabling module autoload.
# Run directly as a PID 1 child with the independent return already armed.
if [ "${fixture:?}" = composer ]; then
    stock_composer_timer_alive || end_inventory "Composer timer missing before retention"
    prior_status=0
    /grizzly-composer/trace-collector prior-console || prior_status=$?
    case $prior_status in
        0) stock_inventory_log "Composer prior rescue confirmed" ;;
        2) end_inventory "Composer re-entry recovered, startup suppressed" ;;
        *) end_inventory "Composer prior evidence unavailable or incomplete, startup suppressed" ;;
    esac
    stock_composer_timer_alive || end_inventory "Composer timer missing after retention"
fi
