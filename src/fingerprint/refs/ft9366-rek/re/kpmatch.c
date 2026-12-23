/*
 * kpmatch: keypoint matcher for FT9366 frames (SIGFM-style), offline lab.
 *
 *   gcc -O2 -o kpmatch kpmatch.c -lm
 *   ./kpmatch [--ratio=0.8] [--tol=3] ENROLL.. -- GENUINE.. -- IMPOSTOR..
 *
 * Input: 64x80 8-bit PGM, 255 = no finger contact (prep.c output).
 * 1. Harris corners (ridge endings, bifurcations, sweat pores)
 * 2. descriptor: zero-mean, unit-norm 13x13 patch
 * 3. ratio test: keep a match only if it is clearly better than the
 *    runner-up (periodic ridge patches match everywhere and drop out)
 * 4. RANSAC over rigid transforms: score = matches agreeing on one pose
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
#define MAX_KP 96
#define PR 6                     /* patch radius */
#define PD ((2 * PR + 1) * (2 * PR + 1))

typedef struct
{
  float x, y;
  float d[PD];
} Kp;

typedef struct
{
  unsigned char px[N];
  Kp kp[MAX_KP];
  int nkp;
} Img;

static double ratio = 0.8;
static double tol = 3.0;
static double max_rot = 25;      /* degrees */
static int max_kp = 60;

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

static int
patch_valid (const unsigned char *px, int x, int y, int r)
{
  for (int dy = -r; dy <= r; dy++)
    for (int dx = -r; dx <= r; dx++)
      {
        int xx = x + dx, yy = y + dy;
        if (xx < 0 || xx >= W || yy < 0 || yy >= H || px[yy * W + xx] == NONE)
          return 0;
      }
  return 1;
}

static void
detect (Img *img)
{
  static double ix[N], iy[N], sxx[N], syy[N], sxy[N], resp[N];
  const unsigned char *p = img->px;
  int cand[N], nc = 0;

  memset (ix, 0, sizeof ix);
  memset (iy, 0, sizeof iy);
  for (int y = 1; y < H - 1; y++)
    for (int x = 1; x < W - 1; x++)
      {
        if (!patch_valid (p, x, y, 1))
          continue;
#define P(dx, dy) p[(y + (dy)) * W + x + (dx)]
        ix[y * W + x] = (P (1, -1) + 2 * P (1, 0) + P (1, 1)) - (P (-1, -1) + 2 * P (-1, 0) + P (-1, 1));
        iy[y * W + x] = (P (-1, 1) + 2 * P (0, 1) + P (1, 1)) - (P (-1, -1) + 2 * P (0, -1) + P (1, -1));
#undef P
      }

  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++)
      {
        double a = 0, b = 0, c = 0;
        for (int dy = -2; dy <= 2; dy++)
          for (int dx = -2; dx <= 2; dx++)
            {
              int xx = x + dx, yy = y + dy;
              if (xx < 0 || xx >= W || yy < 0 || yy >= H)
                continue;
              double gx = ix[yy * W + xx], gy = iy[yy * W + xx];
              a += gx * gx; b += gy * gy; c += gx * gy;
            }
        sxx[y * W + x] = a; syy[y * W + x] = b; sxy[y * W + x] = c;
        resp[y * W + x] = a * b - c * c - 0.04 * (a + b) * (a + b);
      }

  /* local maxima far enough from the finger edge to hold a full patch */
  for (int y = PR + 1; y < H - PR - 1; y++)
    for (int x = PR + 1; x < W - PR - 1; x++)
      {
        double r = resp[y * W + x];
        int is_max = r > 0;
        for (int dy = -2; dy <= 2 && is_max; dy++)
          for (int dx = -2; dx <= 2 && is_max; dx++)
            if ((dx || dy) && resp[(y + dy) * W + x + dx] >= r)
              is_max = 0;
        if (is_max && patch_valid (p, x, y, PR + 1))
          cand[nc++] = y * W + x;
      }

  /* strongest max_kp */
  for (int i = 0; i < nc; i++)
    for (int j = i + 1; j < nc; j++)
      if (resp[cand[j]] > resp[cand[i]])
        {
          int t = cand[i]; cand[i] = cand[j]; cand[j] = t;
        }
  img->nkp = nc < max_kp ? nc : max_kp;

  for (int k = 0; k < img->nkp; k++)
    {
      Kp *kp = &img->kp[k];
      int x = cand[k] % W, y = cand[k] / W, i = 0;
      double mean = 0, norm = 0;

      kp->x = x;
      kp->y = y;
      for (int dy = -PR; dy <= PR; dy++)
        for (int dx = -PR; dx <= PR; dx++)
          mean += kp->d[i++] = p[(y + dy) * W + x + dx];
      mean /= PD;
      for (i = 0; i < PD; i++)
        {
          kp->d[i] -= mean;
          norm += kp->d[i] * kp->d[i];
        }
      norm = sqrt (norm) + 1e-9;
      for (i = 0; i < PD; i++)
        kp->d[i] /= norm;
    }
}

static double
corr (const Kp *a, const Kp *b)
{
  double s = 0;
  for (int i = 0; i < PD; i++)
    s += a->d[i] * b->d[i];
  return s;
}

typedef struct
{
  int p, t;
} Pair;

/* probe keypoints -> template keypoints that pass the ratio test */
static int
match_kps (const Img *t, const Img *p, Pair *out)
{
  int n = 0;

  for (int i = 0; i < p->nkp; i++)
    {
      double best = -2, second = -2;
      int bj = -1;
      for (int j = 0; j < t->nkp; j++)
        {
          double c = corr (&p->kp[i], &t->kp[j]);
          if (c > best)
            {
              second = best;
              best = c;
              bj = j;
            }
          else if (c > second)
            second = c;
        }
      /* correlation: 1 = identical. ratio test on the distances (1 - corr) */
      if (bj >= 0 && best > 0.5 && (1 - best) < ratio * (1 - second))
        out[n++] = (Pair) { i, bj };
    }
  return n;
}

/* largest set of pairs consistent with one rotation + translation */
static int
ransac (const Img *t, const Img *p, const Pair *m, int n)
{
  int best = 0;

  for (int a = 0; a < n; a++)
    for (int b = a + 1; b < n; b++)
      {
        const Kp *pa = &p->kp[m[a].p], *pb = &p->kp[m[b].p];
        const Kp *ta = &t->kp[m[a].t], *tb = &t->kp[m[b].t];
        double pdx = pb->x - pa->x, pdy = pb->y - pa->y;
        double tdx = tb->x - ta->x, tdy = tb->y - ta->y;
        double lp = hypot (pdx, pdy), lt = hypot (tdx, tdy);

        if (lp < 6 || fabs (lp - lt) > tol)
          continue;
        double ang = atan2 (tdy, tdx) - atan2 (pdy, pdx);
        while (ang > M_PI) ang -= 2 * M_PI;
        while (ang < -M_PI) ang += 2 * M_PI;
        if (fabs (ang) > max_rot * M_PI / 180)
          continue;

        double c = cos (ang), s = sin (ang);
        double tx = ta->x - (c * pa->x - s * pa->y), ty = ta->y - (s * pa->x + c * pa->y);
        int inl = 0;
        for (int k = 0; k < n; k++)
          {
            const Kp *pk = &p->kp[m[k].p], *tk = &t->kp[m[k].t];
            double x = c * pk->x - s * pk->y + tx, y = s * pk->x + c * pk->y + ty;
            if (hypot (x - tk->x, y - tk->y) <= tol)
              inl++;
          }
        if (inl > best)
          best = inl;
      }
  return best;
}

static int
score (const Img *t, const Img *p)
{
  Pair m[MAX_KP];
  int n = match_kps (t, p, m);
  return n >= 2 ? ransac (t, p, m, n) : 0;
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
      if (!strncmp (argv[i], "--ratio=", 8)) { ratio = atof (argv[i] + 8); continue; }
      if (!strncmp (argv[i], "--tol=", 6)) { tol = atof (argv[i] + 6); continue; }
      if (!strncmp (argv[i], "--kp=", 5)) { max_kp = atoi (argv[i] + 5); continue; }
      if (s > 2 || n[s] >= MAX_IMG || load (argv[i], &sets[s][n[s]]) < 0)
        continue;
      detect (&sets[s][n[s]]);
      n[s]++;
    }

  printf ("enroll %d genuine %d impostor %d | ratio %.2f tol %.1f kp %d\n",
          n[0], n[1], n[2], ratio, tol, max_kp);
  for (s = 1; s <= 2; s++)
    for (int i = 0; i < n[s]; i++)
      {
        int best = 0, total = 0;
        for (int j = 0; j < n[0]; j++)
          {
            int sc = score (&sets[0][j], &sets[s][i]);
            total += sc;
            if (sc > best)
              best = sc;
          }
        printf ("%s %2d  kps %2d  best %2d  sum %3d\n",
                s == 1 ? "genuine " : "IMPOSTOR", i, sets[s][i].nkp, best, total);
      }
  return 0;
}
