/* SPDX-License-Identifier: Apache-2.0 */
/* f3_file.h: arquivos em /user com segurança. No relógio real, gravações de 2 KB a cada toque reiniciaram a pulseira; 128 bytes 3 s depois de uma mudança, não
 * (fit3-toolkit docs/details.md, seção 4). Regra deste repositório: no máximo 4 KB por gravação, e gravar raramente (ao parar, ao sair, ou alguns segundos depois de mudar). */
#ifndef F3_FILE_H
#define F3_FILE_H
#include "ui.h"

#define F3_FILE_MAX 4096

enum { FILE_OK = 1, FILE_ERROR = 2, FILE_TOO_BIG = 3 };

/* grava `n` bytes num arquivo novo (substitui o anterior). Mais de 4 KB: recusa sem abrir o arquivo. */
H int file_save(const char *path, const void *p, u32 n) {
    if (n > F3_FILE_MAX) return FILE_TOO_BIG;
    i32 fd = f_open(path, "w");
    if (fd < 0) return FILE_ERROR;
    int ok = f_write(fd, p, n) == (i32)n;
    f_close(fd);
    return ok ? FILE_OK : FILE_ERROR;
}
/* lê exatamente `n` bytes; 1 = leu tudo. (É o blob_load do ui.h, com nome do mesmo estilo.) */
H int file_load(const char *path, void *p, u32 n) { return blob_load(path, p, n); }
#endif
