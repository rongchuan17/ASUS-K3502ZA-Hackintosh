/*
 * matchlab: try matcher variants offline on dumped FT9366 images.
 *
 *   gcc -O2 -o matchlab matchlab.c -lm
 *   ./matchlab [--smooth=r] [--overlap=n] ENROLL.. -- GENUINE.. -- IMPOSTOR..
 *
 * Images are the driver's FT9366_DUMP output: 64x80 PGM, 255 = no finger.
 * Genuine scores also include leave-one-out over the enroll set.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define W 64
#define H 80
#define N (W * H)
#define NONE 255
#define MAX_IMG 64
#define TOPK 8

typedef struct
{
  unsigned char px[N];
} Img;

typedef struct
{
  double score;
  int    rot, dx, dy;
} Cand;

static int min_overlap = 1200;
static int max_rot = 12, rot_step = 4;
static int block = 16;
static int smooth = 0;

/* dead pixel block seen in every capture of this unit */
static void
mask_dead (Img *img)
{
  for (int y = 35; y <= 36; y++)
    for (int x = 30; x <= 31; x++)
      img->px[y * W + x] = NONE;
}

/* box blur over valid pixels: flattens sweat pores into solid ridges */
static void
blur (Img *img, int r)
{
  unsigned char out[N];

  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++)
      {
        int sum = 0, n = 0;
        if (img->px[y * W + x] == NONE)
          {
            out[y * W + x] = NONE;
            continue;
          }
        for (int dy = -r; dy <= r; dy++)
          for (int dx = -r; dx <= r; dx++)
            {
              int yy = y + dy, xx = x + dx;
              if (yy < 0 || yy >= H || xx < 0 || xx >= W || img->px[yy * W + xx] == NONE)
                continue;
              sum += img->px[yy * W + xx];
              n++;
            }
        out[y * W + x] = sum / n;
      }
  memcpy (img->px, out, N);
}

static int
load (const char *path, Img *img)
{
  FILE *f = fopen (path, "rb");
  int w, h, m;

  if (!f || fscanf (f, "P5 %d %d %d", &w, &h, &m) != 3 || w != W || h != H)
    return -1;
  fgetc (f);
  if (fread (img->px, 1, N, f) != N)
    return -1;
  fclose (f);
  return 0;
}

static void
rotate (const unsigned char *src, unsigned char *dst, double deg)
{
  double c = cos (deg * M_PI / 180), s = sin (deg * M_PI / 180);
  double cx = (W - 1) / 2.0, cy = (H - 1) / 2.0;

  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++)
      {
        int sx = lround (cx + (x - cx) * c + (y - cy) * s);
        int sy = lround (cy - (x - cx) * s + (y - cy) * c);
        dst[y * W + x] = (sx < 0 || sx >= W || sy < 0 || sy >= H) ? NONE : src[sy * W + sx];
      }
}

/* NCC over the rectangle [x0,x1)x[y0,y1) of tmpl vs probe shifted by dx,dy */
static double
ncc_rect (const unsigned char *t, const unsigned char *p, int dx, int dy,
          int x0, int y0, int x1, int y1, int step, int *count)
{
  double sa = 0, sb = 0, saa = 0, sbb = 0, sab = 0, va, vb;
  int n = 0;

  x0 = x0 > dx ? x0 : dx;
  y0 = y0 > dy ? y0 : dy;
  x1 = x1 < W + dx ? x1 : W + dx;
  y1 = y1 < H + dy ? y1 : H + dy;
  for (int y = y0; y < y1; y += step)
    for (int x = x0; x < x1; x += step)
      {
        int a = t[y * W + x], b = p[(y - dy) * W + (x - dx)];
        if (a == NONE || b == NONE)
          continue;
        sa += a; sb += b; saa += a * a; sbb += b * b; sab += a * b;
        n++;
      }
  *count = n * step * step;
  if (n < 8)
    return -1;
  va = saa - sa * sa / n;
  vb = sbb - sb * sb / n;
  if (va <= 0 || vb <= 0)
    return -1;
  return (sab - sa * sb / n) / sqrt (va * vb);
}

static double
ncc (const unsigned char *t, const unsigned char *p, int dx, int dy, int step)
{
  int n;
  double s = ncc_rect (t, p, dx, dy, 0, 0, W, H, step, &n);
  return n < min_overlap ? -1 : s;
}

/* robust score: 25th percentile of per-block NCC over the overlap */
static double
block_score (const unsigned char *t, const unsigned char *p, int dx, int dy)
{
  double s[64];
  int k = 0;

  for (int by = 0; by < H; by += block)
    for (int bx = 0; bx < W; bx += block)
      {
        int n;
        double v = ncc_rect (t, p, dx, dy, bx, by, bx + block, by + block, 1, &n);
        if (n >= block * block / 2)
          s[k++] = v;
      }
  if (k < 3)
    return -1;
  for (int i = 1; i < k; i++)
    for (int j = i; j > 0 && s[j] < s[j - 1]; j--)
      {
        double tmp = s[j]; s[j] = s[j - 1]; s[j - 1] = tmp;
      }
  return s[k / 4];
}

/* ---- band-limited phase-only correlation -------------------------------- */

#include <complex.h>

#define FS 128          /* FFT size: image is padded into FS x FS */
static int poc_band = 32;   /* keep |freq| < band (cycles per FS px) */
static int use_poc = 0;

static void
fft1 (double complex *a, int n, int stride, int inverse)
{
  /* in-place iterative radix-2 on a[0], a[stride], ... */
  for (int i = 1, j = 0; i < n; i++)
    {
      int bit = n >> 1;
      for (; j & bit; bit >>= 1)
        j ^= bit;
      j ^= bit;
      if (i < j)
        {
          double complex t = a[i * stride]; a[i * stride] = a[j * stride]; a[j * stride] = t;
        }
    }
  for (int len = 2; len <= n; len <<= 1)
    {
      double ang = 2 * M_PI / len * (inverse ? 1 : -1);
      double complex wl = cexp (I * ang);
      for (int i = 0; i < n; i += len)
        {
          double complex w = 1;
          for (int j = 0; j < len / 2; j++)
            {
              double complex u = a[(i + j) * stride], v = a[(i + j + len / 2) * stride] * w;
              a[(i + j) * stride] = u + v;
              a[(i + j + len / 2) * stride] = u - v;
              w *= wl;
            }
        }
    }
}

static void
fft2 (double complex *a, int n, int inverse)
{
  for (int y = 0; y < n; y++)
    fft1 (a + y * n, n, 1, inverse);
  for (int x = 0; x < n; x++)
    fft1 (a + x, n, n, inverse);
}

/* image -> zero-mean, Hann-windowed, padded spectrum; NONE pixels count as mean */
static void
spectrum (const unsigned char *px, double complex *out)
{
  double mean = 0;
  int n = 0;

  for (int i = 0; i < N; i++)
    if (px[i] != NONE)
      {
        mean += px[i];
        n++;
      }
  mean = n ? mean / n : 128;

  for (int i = 0; i < FS * FS; i++)
    out[i] = 0;
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++)
      {
        double v = px[y * W + x] == NONE ? 0 : px[y * W + x] - mean;
        double wx = 0.5 - 0.5 * cos (2 * M_PI * (x + 0.5) / W);
        double wy = 0.5 - 0.5 * cos (2 * M_PI * (y + 0.5) / H);
        out[(y + (FS - H) / 2) * FS + x + (FS - W) / 2] = v * wx * wy;
      }
  fft2 (out, FS, 0);
}

/* peak of the band-limited POC surface between two spectra */
static double
poc_peak (const double complex *F, const double complex *G)
{
  const int L = 2 * poc_band;
  static double complex r[128 * 128];
  double peak = 0;

  for (int v = 0; v < L; v++)
    for (int u = 0; u < L; u++)
      {
        /* band index -> FFT index (negative frequencies wrap) */
        int fu = (u + FS - poc_band) % FS, fv = (v + FS - poc_band) % FS;
        double complex c = F[fv * FS + fu] * conj (G[fv * FS + fu]);
        double m = cabs (c);
        /* shift so the band's DC lands at index 0 */
        int su = (u + poc_band) % L, sv = (v + poc_band) % L;
        r[sv * L + su] = m > 1e-9 ? c / m : 0;
      }
  fft2 (r, L, 1);
  for (int i = 0; i < L * L; i++)
    {
      double v = creal (r[i]) / (L * L);
      if (v > peak)
        peak = v;
    }
  return peak;
}

static double
poc_score (const Img *t, const Img *p)
{
  static double complex F[FS * FS], G[FS * FS];
  unsigned char r[N];
  double best = 0;

  spectrum (t->px, F);
  for (int rot = -max_rot; rot <= max_rot; rot += 3)
    {
      rotate (p->px, r, rot);
      spectrum (r, G);
      double s = poc_peak (F, G);
      if (s > best)
        best = s;
    }
  return best;
}

/* ---- minutiae: ridge endings / bifurcations on the thinned ridge map ---- */

#define MAX_MINU 128

typedef struct
{
  int x, y, type;   /* type: 1 ending, 3 bifurcation */
} Minu;

static int use_minu = 0;
static int minu_tol = 4;     /* px: how close two minutiae must land */
static int minu_border = 5;  /* ignore minutiae this close to the finger edge */

static void blur (Img *img, int r);

static int
thin_pass (unsigned char *b, int pass)
{
  static unsigned char del[N];
  int changed = 0;

  memset (del, 0, N);
  for (int y = 1; y < H - 1; y++)
    for (int x = 1; x < W - 1; x++)
      {
        if (!b[y * W + x])
          continue;
        int p[9] = {
          b[(y - 1) * W + x], b[(y - 1) * W + x + 1], b[y * W + x + 1], b[(y + 1) * W + x + 1],
          b[(y + 1) * W + x], b[(y + 1) * W + x - 1], b[y * W + x - 1], b[(y - 1) * W + x - 1],
        };
        int nb = 0, tr = 0;
        for (int i = 0; i < 8; i++)
          {
            nb += p[i];
            tr += !p[i] && p[(i + 1) % 8];
          }
        if (nb < 2 || nb > 6 || tr != 1)
          continue;
        /* p[0]=N p[2]=E p[4]=S p[6]=W */
        if (pass == 0 && (p[0] * p[2] * p[4] || p[2] * p[4] * p[6]))
          continue;
        if (pass == 1 && (p[0] * p[2] * p[6] || p[0] * p[4] * p[6]))
          continue;
        del[y * W + x] = 1;
        changed = 1;
      }
  for (int i = 0; i < N; i++)
    if (del[i])
      b[i] = 0;
  return changed;
}

static int
near_edge (const unsigned char *px, int x, int y)
{
  for (int dy = -minu_border; dy <= minu_border; dy++)
    for (int dx = -minu_border; dx <= minu_border; dx++)
      {
        int xx = x + dx, yy = y + dy;
        if (xx < 0 || xx >= W || yy < 0 || yy >= H || px[yy * W + xx] == NONE)
          return 1;
      }
  return 0;
}

static int
extract_minutiae (const unsigned char *src, Minu *out)
{
  Img tmp;
  unsigned char b[N];
  Minu m[MAX_MINU];
  int n = 0, k = 0;

  memcpy (tmp.px, src, N);
  blur (&tmp, 1);                        /* join sweat pores into solid ridges */
  for (int i = 0; i < N; i++)
    b[i] = tmp.px[i] != NONE && tmp.px[i] < 128;
  while (thin_pass (b, 0) | thin_pass (b, 1))
    ;

  for (int y = 1; y < H - 1 && n < MAX_MINU; y++)
    for (int x = 1; x < W - 1 && n < MAX_MINU; x++)
      {
        if (!b[y * W + x] || near_edge (src, x, y))
          continue;
        int p[8] = {
          b[(y - 1) * W + x], b[(y - 1) * W + x + 1], b[y * W + x + 1], b[(y + 1) * W + x + 1],
          b[(y + 1) * W + x], b[(y + 1) * W + x - 1], b[y * W + x - 1], b[(y - 1) * W + x - 1],
        };
        int cn = 0;
        for (int i = 0; i < 8; i++)
          cn += p[i] != p[(i + 1) % 8];
        cn /= 2;
        if (cn == 1 || cn == 3)
          m[n++] = (Minu) { x, y, cn };
      }

  /* two endings facing each other a few px apart = a ridge broken by noise */
  for (int i = 0; i < n; i++)
    {
      int drop = 0;
      for (int j = 0; j < n && !drop; j++)
        if (i != j && m[i].type == 1 && m[j].type == 1 &&
            abs (m[i].x - m[j].x) + abs (m[i].y - m[j].y) <= 6)
          drop = 1;
      if (!drop)
        out[k++] = m[i];
    }
  return k;
}

/* matched minutiae of probe (rotated by rot, shifted by dx,dy) against tmpl */
static double
minu_score (const unsigned char *tpx, const Minu *tm, int nt,
            const unsigned char *rotated, const Minu *pm, int np,
            int rot, int dx, int dy)
{
  double c = cos (rot * M_PI / 180), s = sin (rot * M_PI / 180);
  double cx = (W - 1) / 2.0, cy = (H - 1) / 2.0;
  int used[MAX_MINU] = { 0 };
  int matched = 0, np_in = 0, nt_in = 0;

  for (int i = 0; i < np; i++)
    {
      /* inverse of rotate(): where the probe minutia sits in the rotated image */
      double x = cx + (pm[i].x - cx) * c - (pm[i].y - cy) * s;
      double y = cy + (pm[i].x - cx) * s + (pm[i].y - cy) * c;
      int tx = lround (x + dx), ty = lround (y + dy);

      if (tx < 0 || tx >= W || ty < 0 || ty >= H || tpx[ty * W + tx] == NONE)
        continue;
      np_in++;
      for (int j = 0; j < nt; j++)
        if (!used[j] && abs (tm[j].x - tx) <= minu_tol && abs (tm[j].y - ty) <= minu_tol)
          {
            used[j] = 1;
            matched++;
            break;
          }
    }
  for (int j = 0; j < nt; j++)
    {
      int px = tm[j].x - dx, py = tm[j].y - dy;
      if (px >= 0 && px < W && py >= 0 && py < H && rotated[py * W + px] != NONE)
        nt_in++;
    }

  int denom = np_in > nt_in ? np_in : nt_in;
  if (denom < 4)
    denom = 4;
  /* integer part: matched pairs, fraction: share of overlapping minutiae */
  return matched + (double) matched / (denom + 1);
}

static void
match (const Img *t, const Img *p, double *global, double *robust)
{
  unsigned char r[N];
  Cand top[TOPK];
  int ntop = 0;

  if (use_poc)
    {
      *global = -1;
      *robust = poc_score (t, p);
      return;
    }

  for (int rot = -max_rot; rot <= max_rot; rot += rot_step)
    {
      rotate (p->px, r, rot);
      for (int dy = -28; dy <= 28; dy += 2)
        for (int dx = -24; dx <= 24; dx += 2)
          {
            double s = ncc (t->px, r, dx, dy, 2);
            int i;
            if (ntop == TOPK && s <= top[TOPK - 1].score)
              continue;
            i = ntop < TOPK ? ntop++ : TOPK - 1;
            top[i] = (Cand) { s, rot, dx, dy };
            for (; i > 0 && top[i].score > top[i - 1].score; i--)
              {
                Cand tmp = top[i]; top[i] = top[i - 1]; top[i - 1] = tmp;
              }
          }
    }

  Minu tm[MAX_MINU], pm[MAX_MINU];
  int nt = 0, np = 0;

  if (use_minu)
    {
      nt = extract_minutiae (t->px, tm);
      np = extract_minutiae (p->px, pm);
    }

  *global = -1;
  *robust = -1;
  for (int c = 0; c < ntop; c++)
    {
      Cand best = { -1, 0, 0, 0 };

      for (int rot = top[c].rot - rot_step / 2; rot <= top[c].rot + rot_step / 2; rot++)
        {
          rotate (p->px, r, rot);
          for (int dy = top[c].dy - 2; dy <= top[c].dy + 2; dy++)
            for (int dx = top[c].dx - 2; dx <= top[c].dx + 2; dx++)
              {
                double g = ncc (t->px, r, dx, dy, 1);
                if (g < 0)
                  continue;
                if (g > best.score)
                  best = (Cand) { g, rot, dx, dy };
                if (!use_minu)
                  {
                    double b = block_score (t->px, r, dx, dy);
                    if (b > *robust)
                      *robust = b;
                  }
              }
        }
      if (best.score > *global)
        *global = best.score;
      if (use_minu && best.score > 0)
        {
          rotate (p->px, r, best.rot);
          double m = minu_score (t->px, tm, nt, r, pm, np, best.rot, best.dx, best.dy);
          if (m > *robust)
            *robust = m;
        }
    }
}

static void
best_over (const Img *set, int n, int skip, const Img *p, double *g, double *b)
{
  *g = *b = -1;
  for (int i = 0; i < n; i++)
    {
      double gi, bi;
      if (i == skip)
        continue;
      match (&set[i], p, &gi, &bi);
      if (gi > *g) *g = gi;
      if (bi > *b) *b = bi;
    }
}

int
main (int argc, char **argv)
{
  static Img sets[3][MAX_IMG];
  int n[3] = { 0 }, s = 0;

  for (int i = 1; i < argc; i++)
    {
      if (!strcmp (argv[i], "--"))
        {
          s++;
          continue;
        }
      if (!strncmp (argv[i], "--overlap=", 10))
        {
          min_overlap = atoi (argv[i] + 10);
          continue;
        }
      if (!strncmp (argv[i], "--minu", 6))
        {
          use_minu = 1;
          if (argv[i][6] == '=')
            minu_tol = atoi (argv[i] + 7);
          continue;
        }
      if (!strncmp (argv[i], "--poc", 5))
        {
          use_poc = 1;
          if (argv[i][5] == '=')
            poc_band = atoi (argv[i] + 6);
          continue;
        }
      if (!strncmp (argv[i], "--smooth=", 9))
        {
          smooth = atoi (argv[i] + 9);
          continue;
        }
      if (!strncmp (argv[i], "--rot=", 6))
        {
          max_rot = atoi (argv[i] + 6);
          continue;
        }
      if (s > 2 || n[s] >= MAX_IMG || load (argv[i], &sets[s][n[s]]) < 0)
        {
          fprintf (stderr, "skip %s\n", argv[i]);
          continue;
        }
      mask_dead (&sets[s][n[s]]);
      if (smooth)
        blur (&sets[s][n[s]], smooth);
      n[s]++;
    }

  printf ("enroll %d, genuine %d, impostor %d, overlap %d, rot +-%d\n",
          n[0], n[1], n[2], min_overlap, max_rot);
  printf ("%-22s %8s %8s\n", "probe", "global", "block");

  for (int i = 0; i < n[0]; i++)
    {
      double g, b;
      best_over (sets[0], n[0], i, &sets[0][i], &g, &b);
      printf ("genuine  enroll-lo1 %-2d %8.3f %8.3f\n", i, g, b);
    }
  for (int i = 0; i < n[1]; i++)
    {
      double g, b;
      best_over (sets[0], n[0], -1, &sets[1][i], &g, &b);
      printf ("genuine  verify %-6d %8.3f %8.3f\n", i, g, b);
    }
  for (int i = 0; i < n[2]; i++)
    {
      double g, b;
      best_over (sets[0], n[0], -1, &sets[2][i], &g, &b);
      printf ("IMPOSTOR verify %-6d %8.3f %8.3f\n", i, g, b);
    }
  return 0;
}
