// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <string.h>
#include <zstd.h>

#define LIMIT (512UL * 1024 * 1024)

int main(int argc, char **argv)
{
	static unsigned char input[65536], output[65536];
	ZSTD_DCtx *decoder;
	size_t total = 0;
	size_t pending = 1;
	FILE *source;
	int status = 1;

	if (argc != 3 || strcmp(argv[1], "-dc") != 0)
		return 2;
	source = fopen(argv[2], "rb");
	if (!source)
		return 1;
	decoder = ZSTD_createDCtx();
	if (!decoder)
		goto close_source;
	if (ZSTD_isError(ZSTD_DCtx_setParameter(decoder, ZSTD_d_windowLogMax, 27)))
		goto done;
	for (;;) {
		size_t count = fread(input, 1, sizeof(input), source);
		ZSTD_inBuffer compressed = { input, count, 0 };

		if (ferror(source))
			break;
		if (!count) {
			if (!pending && total && fflush(stdout) == 0)
				status = 0;
			break;
		}
		while (compressed.pos < compressed.size) {
			ZSTD_outBuffer plain = { output, sizeof(output), 0 };

			if (!pending)
				goto done;
			pending = ZSTD_decompressStream(decoder, &plain, &compressed);
			if (ZSTD_isError(pending) || plain.pos > LIMIT - total ||
			    fwrite(output, 1, plain.pos, stdout) != plain.pos)
				goto done;
			total += plain.pos;
		}
	}
done:
	ZSTD_freeDCtx(decoder);
close_source:
	fclose(source);
	if (status)
		fputs("D1 Composer payload decompression failed\n", stderr);
	return status;
}
