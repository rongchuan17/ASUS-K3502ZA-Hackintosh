/*
 * prep: turn raw FT9366 dumps (*.frame.pgm + *.bg.pgm, 16-bit) into 8-bit
 * matcher input with a selectable preprocessing, to compare variants offline.
 *
 *   gcc -O2 -o prep prep.c -lm
 *   ./prep MODE OUTDIR base1.frame.pgm base2.frame.pgm ...
 *
 * MODE: localnorm  - what the driver does now (local mean/sd, radius 7)
 *       bandpass   - high-pass (remove radius-8 mean) + blur radius 1, global scale
 *       raw        - background minus frame, global min/max (for looking)
 * Output keeps 255 for pixels without finger contact.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define W 64
#define H 80
#define N (W * H)
#define NONE 255

static int
load16 (const char *path, int *px)
{
  FILE *f = fopen (path, "rb");
  int w, h, m;
  unsigned char b[2 * N];

  if (!f || fscanf (f, "P5 %d %d %d", &w, &h, &m) != 3 || w != W || h != H)
    return -1;
  fgetc (f);
  if (fread (b, 1, 2 * N, f) != 2 * N)
    return -1;
  fclose (f);
  for (int i = 0; i < N; i++)
    px[i] = b[2 * i] << 8 | b[2 * i + 1];
  return 0;
}

/* box mean of radius r (clipped at the border) */
static void
box (const double *in, double *out, int r)
{
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++)
      {
        double s = 0;
        int n = 0;
        for (int dy = -r; dy <= r; dy++)
          for (int dx = -r; dx <= r; dx++)
            {
              int xx = x + dx, yy = y + dy;
              if (xx < 0 || xx >= W || yy < 0 || yy >= H)
                continue;
              s += in[yy * W + xx];
              n++;
            }
        out[y * W + x] = s / n;
      }
}

/* local contrast (sd, radius r) decides which pixels the finger touched */
static void
contact_mask (const double *d, int r, double ratio, unsigned char *mask)
{
  double m[N], sq[N], d2[N], sd[N], mx = 1;

  for (int i = 0; i < N; i++)
    d2[i] = d[i] * d[i];
  box (d, m, r);
  box (d2, sq, r);
  for (int i = 0; i < N; i++)
    {
      sd[i] = sqrt (fmax (sq[i] - m[i] * m[i], 1));
      if (sd[i] > mx)
        mx = sd[i];
    }
  for (int i = 0; i < N; i++)
    mask[i] = sd[i] >= mx * ratio;
}

static void
dead_pixels (double *d)
{
  /* this unit: dead 2x2 block at rows 35-36, cols 30-31 -> neighbour average */
  for (int y = 35; y <= 36; y++)
    for (int x = 30; x <= 31; x++)
      d[y * W + x] = (d[33 * W + x] + d[38 * W + x] + d[y * W + 28] + d[y * W + 33]) / 4;
}

int
main (int argc, char **argv)
{
  if (argc < 4)
    {
      fprintf (stderr, "usage: prep MODE OUTDIR FRAME...\n");
      return 1;
    }
  const char *mode = argv[1], *outdir = argv[2];

  for (int a = 3; a < argc; a++)
    {
      char bgpath[1024], outpath[1024];
      const char *slash = strrchr (argv[a], '/');
      int frame[N], bg[N];
      double d[N], t[N], u[N];
      unsigned char mask[N], out[N];

      snprintf (bgpath, sizeof bgpath, "%.*s.bg.pgm", (int) (strlen (argv[a]) - 10), argv[a]);
      if (load16 (argv[a], frame) || load16 (bgpath, bg))
        {
          fprintf (stderr, "skip %s\n", argv[a]);
          continue;
        }
      for (int i = 0; i < N; i++)
        d[i] = bg[i] - frame[i];
      dead_pixels (d);
      contact_mask (d, 7, 0.3, mask);

      if (!strcmp (mode, "localnorm"))
        {
          double m[N], sq[N], d2[N];
          for (int i = 0; i < N; i++)
            d2[i] = d[i] * d[i];
          box (d, m, 7);
          box (d2, sq, 7);
          for (int i = 0; i < N; i++)
            t[i] = (d[i] - m[i]) / sqrt (fmax (sq[i] - m[i] * m[i], 1));
        }
      else if (!strcmp (mode, "bandpass"))
        {
          box (d, u, 8);                 /* slow background: pressure, DC drift */
          for (int i = 0; i < N; i++)
            u[i] = d[i] - u[i];
          box (u, t, 1);                 /* pores and pixel noise */
        }
      else
        {
          for (int i = 0; i < N; i++)
            t[i] = d[i];
        }

      /* global scale over the contact area */
      double mean = 0, var = 0;
      int n = 0;
      for (int i = 0; i < N; i++)
        if (mask[i])
          {
            mean += t[i];
            n++;
          }
      mean = n ? mean / n : 0;
      for (int i = 0; i < N; i++)
        if (mask[i])
          var += (t[i] - mean) * (t[i] - mean);
      double sd = n ? sqrt (var / n) : 1;
      for (int i = 0; i < N; i++)
        {
          double v = 128 + (t[i] - mean) * 48 / (sd > 0 ? sd : 1);
          out[i] = mask[i] ? (v < 1 ? 1 : v > 254 ? 254 : (unsigned char) v) : NONE;
        }

      snprintf (outpath, sizeof outpath, "%s/%.*s.pgm", outdir,
                (int) (strlen (slash ? slash + 1 : argv[a]) - 10), slash ? slash + 1 : argv[a]);
      FILE *f = fopen (outpath, "wb");
      fprintf (f, "P5 %d %d 255\n", W, H);
      fwrite (out, 1, N, f);
      fclose (f);
    }
  return 0;
}
