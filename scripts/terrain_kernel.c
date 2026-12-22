#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

static uint32_t hash2(int32_t x, int32_t y, uint32_t seed) {
    uint32_t h = (uint32_t)x * 374761393u + (uint32_t)y * 668265263u + seed * 2246822519u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return h ^ (h >> 16);
}

static float grad2(int32_t ix, int32_t iy, float dx, float dy, uint32_t seed) {
    uint32_t h = hash2(ix, iy, seed) & 7u;
    static const float gx[8] = {1, -1, 1, -1, 0.7071f, -0.7071f, 0.7071f, -0.7071f};
    static const float gy[8] = {1, 1, -1, -1, 0.7071f, 0.7071f, -0.7071f, -0.7071f};
    return gx[h] * dx + gy[h] * dy;
}

static float perlin(float x, float y, uint32_t seed) {
    int32_t x0 = (int32_t)floorf(x), y0 = (int32_t)floorf(y);
    float fx = x - x0, fy = y - y0;
    float u = fx * fx * fx * (fx * (fx * 6 - 15) + 10);
    float v = fy * fy * fy * (fy * (fy * 6 - 15) + 10);
    float a = grad2(x0, y0, fx, fy, seed);
    float b = grad2(x0 + 1, y0, fx - 1, fy, seed);
    float c = grad2(x0, y0 + 1, fx, fy - 1, seed);
    float d = grad2(x0 + 1, y0 + 1, fx - 1, fy - 1, seed);
    return (a + u * (b - a)) + v * ((c + u * (d - c)) - (a + u * (b - a)));
}

void fbm(float *out, int32_t w, int32_t h, double x0, double y0, double wavelength,
         int32_t octaves, double gain, double lacunarity, int32_t mode, uint32_t seed) {
    double freq0 = 1.0 / wavelength;
    for (int32_t j = 0; j < h; j++) {
        for (int32_t i = 0; i < w; i++) {
            double px = x0 + i, py = y0 + j;
            double amp = 1.0, f = freq0, sum = 0.0, norm = 0.0, weight = 1.0;
            for (int32_t o = 0; o < octaves; o++) {
                double n = perlin((float)(px * f), (float)(py * f), seed + 131u * o);
                if (mode == 1) {
                    n = 1.0 - fabs(n) * 1.6;
                    if (n < 0) n = 0;
                    n *= n;
                    n *= weight;
                    weight = n * 2.0;
                    if (weight > 1.0) weight = 1.0;
                    if (weight < 0.15) weight = 0.15;
                }
                sum += n * amp;
                norm += amp;
                amp *= gain;
                f *= lacunarity;
            }
            double r = sum / norm;
            out[(size_t)j * w + i] = (float)r;
        }
    }
}

typedef struct { double key; int32_t idx; } HeapItem;

static void heap_push(HeapItem *h, size_t *n, HeapItem it) {
    size_t i = (*n)++;
    while (i > 0) {
        size_t p = (i - 1) >> 1;
        if (h[p].key <= it.key) break;
        h[i] = h[p];
        i = p;
    }
    h[i] = it;
}

static HeapItem heap_pop(HeapItem *h, size_t *n) {
    HeapItem top = h[0];
    HeapItem last = h[--(*n)];
    size_t i = 0;
    for (;;) {
        size_t c = 2 * i + 1;
        if (c >= *n) break;
        if (c + 1 < *n && h[c + 1].key < h[c].key) c++;
        if (h[c].key >= last.key) break;
        h[i] = h[c];
        i = c;
    }
    if (*n > 0) h[i] = last;
    return top;
}

static const int32_t DX[8] = {1, -1, 0, 0, 1, 1, -1, -1};
static const int32_t DY[8] = {0, 0, 1, -1, 1, -1, 1, -1};
static const double DL[8] = {1, 1, 1, 1, 1.41421356237, 1.41421356237, 1.41421356237, 1.41421356237};

void fill_pits(double *z, const uint8_t *fixed, int32_t w, int32_t h, double eps) {
    size_t n = (size_t)w * h;
    uint8_t *done = calloc(n, 1);
    HeapItem *heap = malloc(sizeof(HeapItem) * (n / 2 + 1024));
    size_t hn = 0;
    size_t cap = n / 2 + 1024;
    for (int32_t j = 0; j < h; j++) {
        for (int32_t i = 0; i < w; i++) {
            size_t k = (size_t)j * w + i;
            int border = (i == 0 || j == 0 || i == w - 1 || j == h - 1);
            if (fixed[k] || border) {
                done[k] = 1;
                int32_t seedable = 0;
                for (int d = 0; d < 8 && !seedable; d++) {
                    int32_t ni = i + DX[d], nj = j + DY[d];
                    if (ni < 0 || nj < 0 || ni >= w || nj >= h) continue;
                    size_t nk = (size_t)nj * w + ni;
                    if (!fixed[nk] && !(ni == 0 || nj == 0 || ni == w - 1 || nj == h - 1)) seedable = 1;
                }
                if (seedable && hn < cap) {
                    HeapItem it = {z[k], (int32_t)k};
                    heap_push(heap, &hn, it);
                }
            }
        }
    }
    while (hn > 0) {
        HeapItem it = heap_pop(heap, &hn);
        size_t k = (size_t)it.idx;
        int32_t i = (int32_t)(k % w), j = (int32_t)(k / w);
        for (int d = 0; d < 8; d++) {
            int32_t ni = i + DX[d], nj = j + DY[d];
            if (ni < 0 || nj < 0 || ni >= w || nj >= h) continue;
            size_t nk = (size_t)nj * w + ni;
            if (done[nk]) continue;
            done[nk] = 1;
            double target = z[k] + eps;
            if (z[nk] < target) z[nk] = target;
            if (hn >= cap) {
                cap *= 2;
                heap = realloc(heap, sizeof(HeapItem) * cap);
            }
            HeapItem nit = {z[nk], (int32_t)nk};
            heap_push(heap, &hn, nit);
        }
    }
    free(heap);
    free(done);
}

void stream_power(double *z, const uint8_t *fixed, const float *uplift, float *area_out,
                  int32_t w, int32_t h, int32_t iters, double kd, double m, double dt_scale, double jitter, double amax,
                  const float *kmul, double dif) {
    size_t n = (size_t)w * h;
    int32_t *rec = malloc(sizeof(int32_t) * n);
    int32_t *order = malloc(sizeof(int32_t) * n);
    uint8_t *ndon = malloc(n);
    double *area = malloc(sizeof(double) * n);
    for (int32_t it = 0; it < iters; it++) {
        memset(ndon, 0, n);
        for (int32_t j = 0; j < h; j++) {
            for (int32_t i = 0; i < w; i++) {
                size_t k = (size_t)j * w + i;
                rec[k] = (int32_t)k;
                if (fixed[k]) continue;
                double best = 0.0;
                int32_t bk = -1;
                double zk = z[k];
                for (int d = 0; d < 8; d++) {
                    int32_t ni = i + DX[d], nj = j + DY[d];
                    if (ni < 0 || nj < 0 || ni >= w || nj >= h) continue;
                    size_t nk = (size_t)nj * w + ni;
                    double s = (zk - z[nk]) / DL[d];
                    if (s > 0) s *= 1.0 + jitter * ((double)(hash2((int32_t)k, d, 77u) & 1023u) / 512.0 - 1.0);
                    if (s > best) { best = s; bk = (int32_t)nk; }
                }
                if (bk >= 0) { rec[k] = bk; ndon[bk]++; }
            }
        }
        size_t head = 0, tail = 0;
        for (size_t k = 0; k < n; k++) {
            area[k] = 1.0;
            if (ndon[k] == 0) order[tail++] = (int32_t)k;
        }
        while (head < tail) {
            size_t k = (size_t)order[head++];
            size_t r = (size_t)rec[k];
            if (r != k) {
                area[r] += area[k];
                if (--ndon[r] == 0) order[tail++] = (int32_t)r;
            }
        }
        for (size_t q = tail; q-- > 0;) {
            size_t k = (size_t)order[q];
            if (fixed[k]) continue;
            size_t r = (size_t)rec[k];
            double zk = z[k] + (double)uplift[k] * dt_scale;
            if (r == k) { z[k] = zk; continue; }
            int32_t di = (int32_t)(k % w) - (int32_t)(r % w);
            int32_t dj = (int32_t)(k / w) - (int32_t)(r / w);
            double len = (di != 0 && dj != 0) ? 1.41421356237 : 1.0;
            double f = kd * (kmul ? (double)kmul[k] : 1.0) * pow(area[k] < amax ? area[k] : amax, m) / len;
            z[k] = (zk + f * z[r]) / (1.0 + f);
        }
        if (dif > 0.0) {
            for (int32_t j = 1; j < h - 1; j++) {
                for (int32_t i = 1; i < w - 1; i++) {
                    size_t k = (size_t)j * w + i;
                    if (fixed[k]) continue;
                    double avg = 0.25 * (z[k - 1] + z[k + 1] + z[k - w] + z[k + w]);
                    double nz = z[k] + dif * (avg - z[k]);
                    z[k] = nz;
                }
            }
        }
    }
    if (area_out) for (size_t k = 0; k < n; k++) area_out[k] = (float)area[k];
    free(rec); free(order); free(ndon); free(area);
}

void thermal(float *z, const uint8_t *fixed, int32_t w, int32_t h, int32_t iters,
             double talus, double rate) {
    for (int32_t it = 0; it < iters; it++) {
        for (int32_t j = 1; j < h - 1; j++) {
            for (int32_t i = 1; i < w - 1; i++) {
                size_t k = (size_t)j * w + i;
                if (fixed && fixed[k]) continue;
                double zk = z[k];
                double maxd = 0, tot = 0;
                int32_t cnt = 0;
                double diffs[8];
                for (int d = 0; d < 8; d++) {
                    size_t nk = (size_t)(j + DY[d]) * w + (i + DX[d]);
                    double dd = (zk - z[nk]) - talus * DL[d];
                    diffs[d] = dd > 0 ? dd : 0;
                    if (dd > 0) { tot += dd; cnt++; if (dd > maxd) maxd = dd; }
                }
                if (cnt == 0) continue;
                double move = rate * maxd;
                z[k] -= (float)move;
                for (int d = 0; d < 8; d++) {
                    if (diffs[d] <= 0) continue;
                    size_t nk = (size_t)(j + DY[d]) * w + (i + DX[d]);
                    if (fixed && fixed[nk]) continue;
                    z[nk] += (float)(move * diffs[d] / tot);
                }
            }
        }
    }
}
