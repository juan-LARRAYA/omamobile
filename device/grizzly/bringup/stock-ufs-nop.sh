# SPDX-License-Identifier: MIT
# shellcheck shell=sh
# Appended only to the D1 v4 helper. Never fetch through an MMIO pointer.
stock_ufs_nop_enable() {
    stock_ufs_dual_lane && [ "$ufs_irq_timing" = yes ] || return 1
    IFS= read -r nop_clock < "$ufs_trace_instance/trace_clock" || return 1
    case $nop_clock in *'[mono]'*) ;; *) return 1 ;; esac
    printf '0\n' > "$ufs_trace_instance/options/overwrite" || return 1
    stock_ufs_delivery_enable || return 1
    # Mode is the HBA byte +0x131d. Tag is the reserved LRB index.
    stock_ufs_uic_add nop_begin 'ufshcd_verify_dev_init+0x18 timeout=+2536(%x19):u32' &&
    stock_ufs_uic_add nop_attempt 'ufshcd_exec_dev_cmd+0x1c kind=%x1:u32 tag=%x19:u32 timeout=%x2:u32 mcq=+4893(%x0):u8' 'kind == 0' &&
    stock_ufs_uic_add nop_ring 'ufshcd_issue_dev_cmd+0x2d0 mask=%x0:x32' &&
    stock_ufs_uic_add nop_queue 'ufshcd_issue_dev_cmd+0x114 tail=%x0:u32' &&
    stock_ufs_uic_add nop_sent 'ufshcd_issue_dev_cmd+0x120 tag=+80(%x20):u32' &&
    stock_ufs_uic_add nop_wait 'ufshcd_wait_for_dev_cmd+0x3c remaining=%x0:u64' &&
    stock_ufs_uic_add nop_clear 'ufshcd_wait_for_dev_cmd+0xa4 tag=%x1:u32' &&
    stock_ufs_uic_add nop_cleared 'ufshcd_wait_for_dev_cmd+0xa8 ret=%x0:s32' &&
    stock_ufs_uic_add nop_outstanding 'ufshcd_wait_for_dev_cmd+0xd4 shifted=%x8:x32' &&
    stock_ufs_uic_add nop_clear_error 'ufshcd_wait_for_dev_cmd+0x128 shifted=%x8:x32' &&
    stock_ufs_uic_add nop_recheck 'ufshcd_wait_for_dev_cmd+0xec remaining=%x0:u64' &&
    stock_ufs_uic_add nop_result 'ufshcd_issue_dev_cmd+0x130 ret=%x0:s32' &&
    stock_ufs_uic_add nop_end 'ufshcd_verify_dev_init+0x14c ret=%x20:s32' &&
    # Existing read results. A clear-path read is already after the
    # software clear write and cannot establish earlier device progress.
    stock_ufs_uic_add nop_enter 'ufshcd_intr+0x4 irq=%x0:u32' &&
    stock_ufs_uic_add nop_first 'ufshcd_intr+0x44 status=%x0:x32' &&
    stock_ufs_uic_add nop_status 'ufshcd_intr+0xe0 status=%x20:x32 enable=%x0:x32' &&
    stock_ufs_uic_add nop_ack 'ufshcd_intr+0xec pending=%x22:x32' &&
    stock_ufs_uic_add nop_poll 'ufshcd_poll+0x6c doorbell=%x0:x32' &&
    stock_ufs_uic_add nop_done 'ufshcd_poll+0x7c completed=%x9:x64' &&
    stock_ufs_uic_add nop_complete 'ufshcd_compl_one_cqe+0x2e0 tag=+80(%x21):u32' &&
    stock_ufs_uic_add nop_exit 'ufshcd_intr+0xac8 handled=%x0:u32'
}

stock_ufs_nop_dump() {
    # Never export task names, raw probe sites, pointer values or unrelated
    # transactions. Keep the CPU 0 counters bounded even on a silent wait.
    nop_output=$("$ufs_trace_bb" awk -v names="$ufs_uic_probes" '
        BEGIN {
            n=split(names,list," ")
            for (i=1;i<=n;i++) allowed[list[i]]=1
            idle="unknown"
        }
        function emit(text) {
            if (++selected<=256) print text
        }
        function edge(part,    dt) {
            if (phase!="") {
                dt=now-start
                if (dt-last>gap) gap=dt-last
                emit(sprintf("cpu0 attempt=%d part=%s idle=%s duration_us=%d irq=%d enter=%d exit=%d first_us=%d last_us=%d gap_us=%d",
                    attempt,phase,initial,dt,irq,enters,exits,first,(first<0?-1:last),gap))
            }
            phase=part
            initial=idle
            start=now
            first=-1
            irq=enters=exits=gap=last=0
        }
        function activity(    dt) {
            if (phase=="") return
            dt=now-start
            if (first<0) first=dt
            if (dt-last>gap) gap=dt-last
            last=dt
            if (name=="irq_handler_entry") irq++
            else if (idle=="awake") exits++
            else enters++
        }
        function value(key,   j) {
            for (j=1;j<=nf;j++) if (index(fields[j],key "=")==1)
                return substr(fields[j],length(key)+2)
            bad++
            return -1
        }
        function bit(hex,idx,   digit) {
            if (hex !~ /^0x[0-9a-fA-F]+$/ || idx<0 || idx>63) { bad++; return 0 }
            digit=length(hex)-int(idx/4)
            if (digit<3) return 0
            return int((index("0123456789abcdef",tolower(substr(hex,digit,1)))-1)/2^(idx%4))%2
        }
        /entries-in-buffer\/entries-written:/ && match($0, /[0-9]+\/[0-9]+/) {
            split(substr($0,RSTART,RLENGTH),count,"/")
        }
        /LOST EVENTS/ { lost++; next }
        /^#/ { next }
        {
            if (!match($0,/\[[0-9]+\]/)) { bad++; next }
            cpu=substr($0,RSTART+1,RLENGTH-2)
            if (!match($0,/[0-9]+\.[0-9]+: [a-z_]+: /)) { bad++; next }
            split(substr($0,RSTART,RLENGTH),ev,": ")
            body=substr($0,RSTART+RLENGTH)
            name=ev[2]
            now=int(ev[1]*1000000+0.5)
            if (inside && now<prev) bad++
            prev=now
            parsed++
            if (name=="cpu_idle") {
                if (cpu+0 || body !~ /^state=[0-9]+ cpu_id=0$/) { bad++; next }
                idle=(body ~ /^state=4294967295 / ? "awake" : substr(body,7,index(body," ")-7))
                activity()
                next
            }
            if (name ~ /^gia_/) {
                if (body !~ /^dev_name=[^, ]*3c272040[^, ]*, (virq=[0-9]+, hwirq=[0-9]+|hwirq=[0-9]+, virq=[0-9]+)$/) { bad++; next }
                split(body,f,", ")
                hw=substr(f[2],1,1)=="h" ? substr(f[2],7) : substr(f[3],7)
                virq=substr(f[2],1,1)=="v" ? substr(f[2],6) : substr(f[3],6)
                if (name=="gia_domain_map" || name=="gia_irq_unmask") {
                    if (hw!=26 || !virq || (leaf && leaf!=virq)) bad++
                    leaf=virq
                    next
                }
                body="hwirq=" hw " virq=" virq
            } else if (name=="irq_handler_entry") {
                if (body !~ /^irq=[0-9]+ name=.+$/) { bad++; next }
                if (body !~ / name=ufshcd$/) {
                    if (cpu+0) bad++
                    activity()
                    next
                }
                sub(/ name=.*/,"",body)
            } else if (!(name in allowed) || !sub(/^\([^)]*\) /,"",body) ||
                       body !~ /^([a-z]+=(0x[0-9a-fA-F]+|-?[0-9]+) ?)+$/) { bad++; next }
            if (name=="nop_begin") {
                if (++begins!=1) bad++
                inside=1
            }
            if (!inside || (ended && !parent && name!="gia_irq_handler_entry")) next
            nf=split(body,fields," ")
            if (name=="nop_attempt") {
                if (open || parent || ++attempt>10 || value("kind")!=0) bad++
                tag=value("tag")+0
                mcq=value("mcq")+0
                if (tag<0 || tag>63 || mcq>1 || value("timeout")+0<=0) bad++
                open=1
                issued=sent=waited=clearing=clears=checks=completed=parents=0
                expired=0
            }
            emit(ev[1] " cpu=" cpu " attempt=" (ended ? 0 : attempt+0) " " name " " body)
            if (name=="nop_begin" || name=="nop_attempt") next
            if (name=="nop_end") {
                if (open || !attempt || value("ret")!=result) bad++
                if (result!=0 && result!=-110 && attempt!=10) bad++
                ended=1
                # After failure retain one subsequent parent as unattributed
                # evidence (attempt 0). Never infer completion from cleanup.
                if (!parent && result==0) inside=0
                next
            }
            if (name=="gia_irq_handler_entry") {
                if (hw!=410 || parent || !virq) bad++
                parent=virq
                owner=cpu
                action=entered=returned=sampled=await_ack=pending=polling=done=0
                if (phase!="") {
                    if (++parents>1) bad++
                    edge("post_parent")
                }
                next
            }
            if (name=="gia_irq_handler_exit") {
                if (!parent || hw!=410 || virq!=parent || owner!=cpu || !returned) bad++
                parent=0
                if (ended) inside=0
                next
            }
            if (name=="irq_handler_entry" || name ~ /^nop_(enter|first|status|ack|poll|done|complete|exit)$/) {
                if (!parent || owner!=cpu || returned) bad++
                if (name=="irq_handler_entry") {
                    if (action++ || !leaf || value("irq")!=leaf) bad++
                } else if (name=="nop_enter") {
                    if (!action || entered++ || value("irq")!=leaf) bad++
                } else if (!entered) bad++
                else if (name=="nop_first") sampled++
                else if (name=="nop_status") {
                    if (!sampled || await_ack++) bad++
                    expected=bit(value("status"),0)*bit(value("enable"),0)
                } else if (name=="nop_ack") {
                    pending=bit(value("pending"),0)
                    if (!await_ack || pending!=expected) bad++
                    await_ack=done=0
                }
                else if (name=="nop_poll") {
                    if (polling || await_ack || !pending) bad++
                    polling=1
                    busy=bit(value("doorbell"),tag)
                } else if (name=="nop_done") {
                    if (!polling) bad++
                    polling=0
                    done=bit(value("completed"),tag)
                    if (done && busy) bad++
                } else if (name=="nop_complete") {
                    if (!open || !issued || value("tag")!=tag || ++completed>1 ||
                        (!mcq && (!pending || !done))) bad++
                } else if (name=="nop_exit") {
                    if (!sampled || polling || await_ack) bad++
                    returned=1
                }
                next
            }
            if (!open) bad++
            if (name=="nop_ring" || name=="nop_queue") {
                if (issued++ || parent || (name=="nop_queue")!=mcq) bad++
                if (!mcq && !bit(value("mask"),tag)) bad++
                edge("pre_parent")
            } else if (name=="nop_sent") {
                if (!issued || sent++ || value("tag")!=tag) bad++
            } else if (name=="nop_wait") {
                if (!sent || waited++) bad++
                expired=(value("remaining")==0)
                if (expired && phase=="pre_parent") edge("expired_wait")
            } else if (name=="nop_clear") {
                if (!expired || clearing || value("tag")!=tag) bad++
                clearing=1
                clears++
            } else if (name=="nop_cleared") {
                if (!clearing) bad++
                clearing=0
                clear_ret=value("ret")
            } else if (name=="nop_outstanding" || name=="nop_clear_error") {
                if (mcq || clearing || checks>=clears || (name=="nop_clear_error")!=(clear_ret!=0)) bad++
                checks++
                outstanding=bit(value("shifted"),0)
            } else if (name=="nop_recheck") {
                if (!checks || outstanding) bad++
            } else if (name=="nop_result") {
                result=value("ret")+0
                if (!waited || clearing || (expired && !clears) || (!mcq && clears!=checks)) bad++
                if (result==0 && !completed) bad++
                if (result==-11 && (!expired || clear_ret!=0 || (!mcq && !outstanding))) bad++
                edge("")
                open=0
            } else bad++
        }
        END {
            ok=(begins==1 && ended && !open && !parent && leaf && !bad && !lost &&
                count[1]==parsed && count[2]==parsed && selected<=256)
            printf "entries=%d/%d selected=%d attempts=%d leaf=%d malformed=%d lost=%d complete=%d\n",
                parsed,count[2],selected,attempt,leaf,bad,lost,ok
        }
    ' "$ufs_trace_instance/trace") || return 1
    while IFS= read -r nop_line; do
        stock_inventory_log "UFS NOP $nop_line" || return 1
        nop_summary=$nop_line
    done <<EOF_NOP
$nop_output
EOF_NOP
    nop_profile=$("$ufs_trace_bb" awk -v names="$ufs_uic_probes" '
        BEGIN { n=split(names,list," "); for (i=1;i<=n;i++) wanted[list[i]]=1 }
        ($1 in wanted) && $3 ~ /^[0-9]+$/ { delete wanted[$1]; found++; missed+=$3 }
        END { printf "probes=%d missed=%d",found,missed }
    ' "$ufs_trace_mount/kprobe_profile") || return 1
    stock_inventory_log "UFS NOP $nop_profile" || return 1
    [ "$nop_profile" = "probes=21 missed=0" ] || return 1
    case $nop_summary in *' complete=1') return 0 ;; *) return 1 ;; esac
}
