#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#define YES true
typedef struct {double target,start,anchorBefore,finalPresentAt,anchorAfter,anchorChanged,pllOrigin,pllSlot,skippedSlots;} Frame;
int main(int argc,char **argv){
 if(argc!=3)return 1;
 int mode=atoi(argv[1]);
 const double period=atof(argv[2]),slackPeriods=2.;
 double pllOrigin=0.,pllPeriod=period,pllLastAnc=0.;
 bool parityInit=false; long long lastParityGridSlot=0;
 double pllSeen=0.;
 Frame z,*m=&z;
 double obs;
 while(scanf("%lf%lf%lf",&m->target,&m->start,&obs)==3){
  double prior=pllPeriod,span=(obs-pllLastAnc)/prior;
  double tPresent = m->target + slackPeriods * period;
                        double ancSnap = 0.0;
                        int ancChanged = 0;
                        int pllSkipped = 0;
                        if (obs>0.0) {
                            double anc = obs;
                            ancSnap = anc;
                            m->anchorBefore = pllLastAnc;
                            if (!parityInit) {
                                pllOrigin = anc;
                                pllLastAnc = anc;
                                if (mode == 13) {
                                    // Opt-in deterministic phase lock (>= 2.0 periods ahead of m->start) avoiding the ~12ms scanout razor edge.
                                    double floorTarget = m->start + 2.0 * pllPeriod;
                                    long long pairIdx = (long long)ceil((floorTarget - (pllOrigin - 0.5 * pllPeriod)) / (2.0 * pllPeriod));
                                    lastParityGridSlot = pairIdx * 2;
                                } else {
                                    lastParityGridSlot = (long long)llround((m->start + slackPeriods * pllPeriod - pllOrigin) / pllPeriod);
                                }
                                parityInit = YES;
                                ancChanged = 1;
                            } else {
                                if (anc > pllLastAnc && (mode != 14 || anc > pllSeen)) {
                                    if (mode == 14) pllSeen = anc;
                                    ancChanged = 1;
                                    double cycles = round((anc - pllOrigin) / pllPeriod);
                                    if (cycles >= 1.0) {
                                        double errSec = anc - (pllOrigin + cycles * pllPeriod);
                                        if (fabs(errSec) < 0.003) {
                                            pllOrigin += 0.03 * errSec;
                                            if (mode == 14) {
                                                // Estimate from an actual span, independent of run age.
                                                double elapsed = anc - pllLastAnc;
                                                double n = round(elapsed / pllPeriod);
                                                if (n >= 120.0) {
                                                    double observed = elapsed / n;
                                                    if (isfinite(observed) && fabs(observed - period) < 0.00005) {
                                                        double updated = 0.9 * pllPeriod + 0.1 * observed;
                                                        // Keep the current anchor's absolute phase continuous.
                                                        pllOrigin += cycles * (pllPeriod - updated);
                                                        pllPeriod = updated;
                                                    }
                                                    pllLastAnc = anc;
                                                }
                                            } else if (cycles >= 120.0 && ((long long)llround(cycles) % 2) == 0) {
                                                double estPeriod = (anc - pllLastAnc) / round((anc - pllLastAnc) / pllPeriod);
                                                if (fabs(estPeriod - period) < 0.00005) {
                                                    pllPeriod = 0.9 * pllPeriod + 0.1 * estPeriod;
                                                }
                                                pllLastAnc = anc;
                                            }
                                        }
                                    }
                                }
                                lastParityGridSlot += 2;
                            }
                            double minTarget = m->start + ((mode == 13) ? 2.0 : 0.75) * pllPeriod;
                            while ((pllOrigin + (double)lastParityGridSlot * pllPeriod - 0.5 * pllPeriod) < minTarget) {
                                lastParityGridSlot += 2;
                                pllSkipped += 2;
                            }
                            tPresent = pllOrigin + (double)lastParityGridSlot * pllPeriod - 0.5 * pllPeriod;
                        }
                        m->finalPresentAt = tPresent;
                        m->anchorAfter = ancSnap;
                        m->anchorChanged = ancChanged;
                        m->pllOrigin = pllOrigin;
                        m->pllSlot = lastParityGridSlot;
                        m->skippedSlots = pllSkipped;
                        
  printf("%.12f %.12f %.12f %.0f %.0f %.9f %.12f\n",m->finalPresentAt,pllOrigin,pllPeriod,m->pllSlot,m->skippedSlots,span,prior);
 }
 return 0;
}