// Six-component staggered-grid Maxwell diagnostic in units c=1, lengths in um.
// Gaussian current excitation and graded absorbing sponge, no modal
// normalization.
#include <algorithm>
#include <cmath>
#include <iostream>
#include <vector>
using namespace std;
int main(int argc, char **argv) {
  if (argc != 9)
    return 2;
  int res = atoi(argv[1]), pair = atoi(argv[2]);
  double ns = atof(argv[3]), no = atof(argv[4]), R = atof(argv[5]),
         w = atof(argv[6]), gap = atof(argv[7]), lam = atof(argv[8]);
  if (res < 6 || res > 30 || R < 10 || w <= 0 || gap <= 0 || lam <= 0 ||
      ns <= no || no < 1)
    return 2;
  int X = 12 * res, Y = 8 * res, Z = 8 * res, N = X * Y * Z, A = Y * Z, B = Z;
  vector<float> ex(N), ey(N), ez(N), hx(N), hy(N), hz(N), damp(N), coef(N);
  double s = .48, dt = s / res;
  for (int i = 0; i < X; i++)
    for (int j = 0; j < Y; j++)
      for (int k = 0; k < Z; k++) {
        int m = i * A + j * B + k;
        double x = (i + .5) / res - 6, y = (j + .5) / res - 4,
               z = (k + (res % 2 == 0 && res == 10 ? 0. : .5)) / res - 4;
        double bend = R - sqrt(R * R - x * x), u = (w + gap) / 2;
        bool guide = abs(z) < .15 && (abs(y + u + (pair ? bend : 0)) < w / 2 ||
                                      abs(y - u - bend) < w / 2);
        double n = z < -3.15 ? 3.47772 : (z > 2.15 ? 1 : (guide ? ns : no));
        coef[m] = s / (n * n);
        double b = max(
            0.,
            1. - double(min({i, j, k, X - 1 - i, Y - 1 - j, Z - 1 - k})) / res);
        damp[m] = exp(-6 * dt * b * b);
      }
  double direct = 0, cross = 0, peak = 0;
  for (int t = 0; t < ceil(31 / dt); t++) {
    for (int i = 1; i < X - 1; i++)
      for (int j = 1; j < Y - 1; j++)
        for (int k = 1; k < Z - 1; k++) {
          int m = i * A + j * B + k;
          hx[m] =
              damp[m] * (hx[m] - s * (ez[m + B] - ez[m] - ey[m + 1] + ey[m]));
          hy[m] =
              damp[m] * (hy[m] - s * (ex[m + 1] - ex[m] - ez[m + A] + ez[m]));
          hz[m] =
              damp[m] * (hz[m] - s * (ey[m + A] - ey[m] - ex[m + B] + ex[m]));
        }
    for (int i = 1; i < X - 1; i++)
      for (int j = 1; j < Y - 1; j++)
        for (int k = 1; k < Z - 1; k++) {
          int m = i * A + j * B + k;
          ex[m] = damp[m] *
                  (ex[m] + coef[m] * (hz[m] - hz[m - B] - hy[m] + hy[m - 1]));
          ey[m] = damp[m] *
                  (ey[m] + coef[m] * (hx[m] - hx[m - 1] - hz[m] + hz[m - A]));
          ez[m] = damp[m] *
                  (ez[m] + coef[m] * (hy[m] - hy[m - A] - hx[m] + hx[m - B]));
        }
    double tau = t * dt - 5,
           pulse = exp(-tau * tau / 4) * sin(2 * M_PI * tau / lam);
    for (int j = res; j < Y - res; j++)
      for (int k = res; k < Z - res; k++) {
        double y = (j + .5) / res - 4,
               z = (k + (res % 2 == 0 && res == 10 ? 0. : .5)) / res - 4,
               u = (w + gap) / 2, b = R - sqrt(R * R - 16);
        ey[2 * res * A + j * B + k] +=
            pulse *
            exp(-pow((y + u + (pair ? b : 0)) / .52, 2) - pow(z / .24, 2));
        int m = 10 * res * A + j * B + k;
        double e = ex[m] * ex[m] + ey[m] * ey[m] + ez[m] * ez[m];
        peak = max(peak, e);
        if (abs(z) < .5) {
          if (abs(y + u + (pair ? b : 0)) < .75)
            direct += e;
          if (abs(y - u - b) < .75)
            cross += e;
        }
      }
  }
  if (!(direct > 0 && cross > 0 && isfinite(direct + cross) && peak < 1e6))
    return 3;
  cout.precision(12);
  cout << cross / (direct + cross) << " " << peak << "\n";
}
