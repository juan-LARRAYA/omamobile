# SPDX-License-Identifier: BSD-3-Clause
# AudioReach topology for the Motorola Edge 50 Fusion (cusco, SM6450).
# Derived from linux-msm/audioreach-topology SM8450-HDK.m4 (Copyright, Linaro Ltd, 2023).
# Speakers: two mono amplifiers on the first LPASS LPI I2S port. The DSP knows
# that port as the primary interface of LPAIF_VA, with playback on SD0.
# Build: m4 -I <audioreach-topology> Motorola-cusco.m4 > Motorola-cusco.conf
#        alsatplg -c Motorola-cusco.conf -o Motorola-cusco-tplg.bin
# Install as /lib/firmware/qcom/sm6450/Motorola-cusco-tplg.bin
include(`audioreach/audioreach.m4')
include(`audioreach/stream-subgraph.m4')
include(`audioreach/device-subgraph.m4')
include(`util/route.m4')
include(`util/mixer.m4')
include(`audioreach/tokens.m4')
dnl Playback MultiMedia1
STREAM_SG_PCM_ADD(audioreach/subgraph-stream-vol-playback.m4, FRONTEND_DAI_MULTIMEDIA1,
	`S16_LE', 48000, 48000, 2, 2,
	0x00004001, 0x00004001, 0x00006001)
dnl Capture MultiMedia3
STREAM_SG_PCM_ADD(audioreach/subgraph-stream-capture.m4, FRONTEND_DAI_MULTIMEDIA3,
	`S16_LE', 48000, 48000, 1, 2,
	0x00004003, 0x00004003, 0x00006020)
dnl Speaker amplifiers: 32 bit slots, the MFC widens the 16 bit streams
DEVICE_SG_ADD(audioreach/subgraph-device-i2s-mfc-playback.m4, `LPI RX0', LPI_MI2S_RX_0,
	`S32_LE', 48000, 48000, 2, 2,
	LPAIF_INTF_TYPE_VA, I2S_INTF_TYPE_PRIMARY, SD_LINE_IDX_I2S_SD0, DATA_FORMAT_FIXED_POINT,
	0x00004006, 0x00004006, 0x00006060, `LPI_MI2S_RX_0')
dnl Microphones: WCD9370 over the TX SoundWire bus
DEVICE_SG_ADD(audioreach/subgraph-device-codec-dma-capture.m4, `TX_CODEC_DMA_TX_3', TX_CODEC_DMA_TX_3,
	`S16_LE', 48000, 48000, 1, 2,
	LPAIF_INTF_TYPE_RXTX, CODEC_INTF_IDX_TX3, 0, DATA_FORMAT_FIXED_POINT,
	0x00004009, 0x00004009, 0x00006090)
dnl
STREAM_DEVICE_PLAYBACK_MIXER(LPI_MI2S_RX_0, ``LPI_MI2S_RX_0'', ``MultiMedia1'')
STREAM_DEVICE_PLAYBACK_ROUTE(LPI_MI2S_RX_0, ``LPI_MI2S_RX_0 Audio Mixer'', ``MultiMedia1, stream0.logger1'')
STREAM_DEVICE_CAPTURE_MIXER(FRONTEND_DAI_MULTIMEDIA3, ``TX_CODEC_DMA_TX_3'')
STREAM_DEVICE_CAPTURE_ROUTE(FRONTEND_DAI_MULTIMEDIA3, ``MultiMedia3 Mixer'', ``TX_CODEC_DMA_TX_3, device120.logger1'')
