#include "v9_hcp_vp9_gen12.h"
#include "ref/mhw_mi_hwcmd_g12_X.h"
#include "ref/mhw_vdbox_hcp_hwcmd_g12_X.h"
#include "ref/mhw_vdbox_vdenc_hwcmd_g12_X.h"
#include "ref/codec_def_vp9_probs.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <vector>

static inline uint32_t align_up(uint32_t v, uint32_t a) { return (v + a - 1) & ~(a - 1); }

// VP9 constants matching Intel media-driver codec_def_common_vp9.h
static constexpr uint32_t VP9_TX_SIZES            = 4;
static constexpr uint32_t VP9_BLOCK_TYPES         = 2;
static constexpr uint32_t VP9_REF_TYPES           = 2;
static constexpr uint32_t VP9_COEF_BANDS          = 6;
static constexpr uint32_t VP9_PREV_COEF_CONTEXTS  = 6;
static constexpr uint32_t VP9_UNCONSTRAINED_NODES = 3;
static constexpr uint32_t VP9_MBSKIP_CONTEXTS     = 3;
static constexpr uint32_t VP9_INTER_MODE_CONTEXTS = 7;
static constexpr uint32_t VP9_INTER_MODES         = 4;
static constexpr uint32_t VP9_SWITCHABLE_FILTERS  = 3;
static constexpr uint32_t VP9_INTRA_INTER_CTX     = 4;
static constexpr uint32_t VP9_COMP_INTER_CTX      = 5;
static constexpr uint32_t VP9_REF_CONTEXTS        = 5;
static constexpr uint32_t VP9_BLOCK_SIZE_GROUPS   = 4;
static constexpr uint32_t VP9_INTRA_MODES         = 10;
static constexpr uint32_t VP9_PARTITION_CONTEXTS  = 16;
static constexpr uint32_t VP9_PARTITION_TYPES     = 4;
static constexpr uint32_t VP9_MV_JOINTS           = 4;
static constexpr uint32_t VP9_MV_CLASSES          = 11;
static constexpr uint32_t VP9_CLASS0_SIZE         = 2;
static constexpr uint32_t VP9_MV_OFFSET_BITS      = 10;
static constexpr uint32_t VP9_MV_FP_SIZE          = 4;

static_assert(CODECHAL_VP9_INTER_PROB_SIZE == 343, "VP9 inter prob size mismatch");

// Standard VP9 DC/AC dequant lookup tables (index 0 = 8-bit, 1 = 10-bit, 2 = 12-bit)
static const int16_t kVp9DcQlookup[3][256] = {
    {
           4,    8,    8,    9,   10,   11,   12,   12,   13,   14,   15,   16,   17,   18,   19,   19,
          20,   21,   22,   23,   24,   25,   26,   26,   27,   28,   29,   30,   31,   32,   32,   33,
          34,   35,   36,   37,   38,   38,   39,   40,   41,   42,   43,   43,   44,   45,   46,   47,
          48,   48,   49,   50,   51,   52,   53,   53,   54,   55,   56,   57,   57,   58,   59,   60,
          61,   62,   62,   63,   64,   65,   66,   66,   67,   68,   69,   70,   70,   71,   72,   73,
          74,   74,   75,   76,   77,   78,   78,   79,   80,   81,   81,   82,   83,   84,   85,   85,
          87,   88,   90,   92,   93,   95,   96,   98,   99,  101,  102,  104,  105,  107,  108,  110,
         111,  113,  114,  116,  117,  118,  120,  121,  123,  125,  127,  129,  131,  134,  136,  138,
         140,  142,  144,  146,  148,  150,  152,  154,  156,  158,  161,  164,  166,  169,  172,  174,
         177,  180,  182,  185,  187,  190,  192,  195,  199,  202,  205,  208,  211,  214,  217,  220,
         223,  226,  230,  233,  237,  240,  243,  247,  250,  253,  257,  261,  265,  269,  272,  276,
         280,  284,  288,  292,  296,  300,  304,  309,  313,  317,  322,  326,  330,  335,  340,  344,
         349,  354,  359,  364,  369,  374,  379,  384,  389,  395,  400,  406,  411,  417,  423,  429,
         435,  441,  447,  454,  461,  467,  475,  482,  489,  497,  505,  513,  522,  530,  539,  549,
         559,  569,  579,  590,  602,  614,  626,  640,  654,  668,  684,  700,  717,  736,  755,  775,
         796,  819,  843,  869,  896,  925,  955,  988, 1022, 1058, 1098, 1139, 1184, 1232, 1282, 1336,
    }, {
           4,    9,   10,   13,   15,   17,   20,   22,   25,   28,   31,   34,   37,   40,   43,   47,
          50,   53,   57,   60,   64,   68,   71,   75,   78,   82,   86,   90,   93,   97,  101,  105,
         109,  113,  116,  120,  124,  128,  132,  136,  140,  143,  147,  151,  155,  159,  163,  166,
         170,  174,  178,  182,  185,  189,  193,  197,  200,  204,  208,  212,  215,  219,  223,  226,
         230,  233,  237,  241,  244,  248,  251,  255,  259,  262,  266,  269,  273,  276,  280,  283,
         287,  290,  293,  297,  300,  304,  307,  310,  314,  317,  321,  324,  327,  331,  334,  337,
         343,  350,  356,  362,  369,  375,  381,  387,  394,  400,  406,  412,  418,  424,  430,  436,
         442,  448,  454,  460,  466,  472,  478,  484,  490,  499,  507,  516,  525,  533,  542,  550,
         559,  567,  576,  584,  592,  601,  609,  617,  625,  634,  644,  655,  666,  676,  687,  698,
         708,  718,  729,  739,  749,  759,  770,  782,  795,  807,  819,  831,  844,  856,  868,  880,
         891,  906,  920,  933,  947,  961,  975,  988, 1001, 1015, 1030, 1045, 1061, 1076, 1090, 1105,
        1120, 1137, 1153, 1170, 1186, 1202, 1218, 1236, 1253, 1271, 1288, 1306, 1323, 1342, 1361, 1379,
        1398, 1416, 1436, 1456, 1476, 1496, 1516, 1537, 1559, 1580, 1601, 1624, 1647, 1670, 1692, 1717,
        1741, 1766, 1791, 1817, 1844, 1871, 1900, 1929, 1958, 1990, 2021, 2054, 2088, 2123, 2159, 2197,
        2236, 2276, 2319, 2363, 2410, 2458, 2508, 2561, 2616, 2675, 2737, 2802, 2871, 2944, 3020, 3102,
        3188, 3280, 3375, 3478, 3586, 3702, 3823, 3953, 4089, 4236, 4394, 4559, 4737, 4929, 5130, 5347,
    }, {
           4,   12,   18,   25,   33,   41,   50,   60,   70,   80,   91,  103,  115,  127,  140,  153,
         166,  180,  194,  208,  222,  237,  251,  266,  281,  296,  312,  327,  343,  358,  374,  390,
         405,  421,  437,  453,  469,  484,  500,  516,  532,  548,  564,  580,  596,  611,  627,  643,
         659,  674,  690,  706,  721,  737,  752,  768,  783,  798,  814,  829,  844,  859,  874,  889,
         904,  919,  934,  949,  964,  978,  993, 1008, 1022, 1037, 1051, 1065, 1080, 1094, 1108, 1122,
        1136, 1151, 1165, 1179, 1192, 1206, 1220, 1234, 1248, 1261, 1275, 1288, 1302, 1315, 1329, 1342,
        1368, 1393, 1419, 1444, 1469, 1494, 1519, 1544, 1569, 1594, 1618, 1643, 1668, 1692, 1717, 1741,
        1765, 1789, 1814, 1838, 1862, 1885, 1909, 1933, 1957, 1992, 2027, 2061, 2096, 2130, 2165, 2199,
        2233, 2267, 2300, 2334, 2367, 2400, 2434, 2467, 2499, 2532, 2575, 2618, 2661, 2704, 2746, 2788,
        2830, 2872, 2913, 2954, 2995, 3036, 3076, 3127, 3177, 3226, 3275, 3324, 3373, 3421, 3469, 3517,
        3565, 3621, 3677, 3733, 3788, 3843, 3897, 3951, 4005, 4058, 4119, 4181, 4241, 4301, 4361, 4420,
        4479, 4546, 4612, 4677, 4742, 4807, 4871, 4942, 5013, 5083, 5153, 5222, 5291, 5367, 5442, 5517,
        5591, 5665, 5745, 5825, 5905, 5984, 6063, 6149, 6234, 6319, 6404, 6495, 6587, 6678, 6769, 6867,
        6966, 7064, 7163, 7269, 7376, 7483, 7599, 7715, 7832, 7958, 8085, 8214, 8352, 8492, 8635, 8788,
        8945, 9104, 9275, 9450, 9639, 9832,10031,10245,10465,10702,10946,11210,11482,11776,12081,12409,
       12750,13118,13501,13913,14343,14807,15290,15812,16356,16943,17575,18237,18949,19718,20521,21387,
    }
};

static const int16_t kVp9AcQlookup[3][256] = {
    {
           4,    8,    9,   10,   11,   12,   13,   14,   15,   16,   17,   18,   19,   20,   21,   22,
          23,   24,   25,   26,   27,   28,   29,   30,   31,   32,   33,   34,   35,   36,   37,   38,
          39,   40,   41,   42,   43,   44,   45,   46,   47,   48,   49,   50,   51,   52,   53,   54,
          55,   56,   57,   58,   59,   60,   61,   62,   63,   64,   65,   66,   67,   68,   69,   70,
          71,   72,   73,   74,   75,   76,   77,   78,   79,   80,   81,   82,   83,   84,   85,   86,
          87,   88,   89,   90,   91,   92,   93,   94,   95,   96,   97,   98,   99,  100,  101,  102,
         104,  106,  108,  110,  112,  114,  116,  118,  120,  122,  124,  126,  128,  130,  132,  134,
         136,  138,  140,  142,  144,  146,  148,  150,  152,  155,  158,  161,  164,  167,  170,  173,
         176,  179,  182,  185,  188,  191,  194,  197,  200,  203,  207,  211,  215,  219,  223,  227,
         231,  235,  239,  243,  247,  251,  255,  260,  265,  270,  275,  280,  285,  290,  295,  300,
         305,  311,  317,  323,  329,  335,  341,  347,  353,  359,  366,  373,  380,  387,  394,  401,
         408,  416,  424,  432,  440,  448,  456,  465,  474,  483,  492,  501,  510,  520,  530,  540,
         550,  560,  571,  582,  593,  604,  615,  627,  639,  651,  663,  676,  689,  702,  715,  729,
         743,  757,  771,  786,  801,  816,  832,  848,  864,  881,  898,  915,  933,  951,  969,  988,
        1007, 1026, 1046, 1066, 1087, 1108, 1129, 1151, 1173, 1196, 1219, 1243, 1267, 1292, 1317, 1343,
        1369, 1396, 1423, 1451, 1479, 1508, 1537, 1567, 1597, 1628, 1660, 1692, 1725, 1759, 1793, 1828,
    }, {
           4,    9,   11,   13,   16,   18,   21,   24,   27,   30,   33,   37,   40,   44,   48,   51,
          55,   59,   63,   67,   71,   75,   79,   83,   88,   92,   96,  100,  105,  109,  114,  118,
         122,  127,  131,  136,  140,  145,  149,  154,  158,  163,  168,  172,  177,  181,  186,  190,
         195,  199,  204,  208,  213,  217,  222,  226,  231,  235,  240,  244,  249,  253,  258,  262,
         267,  271,  275,  280,  284,  289,  293,  297,  302,  306,  311,  315,  319,  324,  328,  332,
         337,  341,  345,  349,  354,  358,  362,  367,  371,  375,  379,  384,  388,  392,  396,  401,
         409,  417,  425,  433,  441,  449,  458,  466,  474,  482,  490,  498,  506,  514,  523,  531,
         539,  547,  555,  563,  571,  579,  588,  596,  604,  616,  628,  640,  652,  664,  676,  688,
         700,  713,  725,  737,  749,  761,  773,  785,  797,  809,  825,  841,  857,  873,  889,  905,
         922,  938,  954,  970,  986, 1002, 1018, 1038, 1058, 1078, 1098, 1118, 1138, 1158, 1178, 1198,
        1218, 1242, 1266, 1290, 1314, 1338, 1362, 1386, 1411, 1435, 1463, 1491, 1519, 1547, 1575, 1603,
        1631, 1663, 1695, 1727, 1759, 1791, 1823, 1859, 1895, 1931, 1967, 2003, 2039, 2079, 2119, 2159,
        2199, 2239, 2283, 2327, 2371, 2415, 2459, 2507, 2555, 2603, 2651, 2703, 2755, 2807, 2859, 2915,
        2971, 3027, 3083, 3143, 3203, 3263, 3327, 3391, 3455, 3523, 3591, 3659, 3731, 3803, 3876, 3952,
        4028, 4104, 4184, 4264, 4348, 4432, 4516, 4604, 4692, 4784, 4876, 4972, 5068, 5168, 5268, 5372,
        5476, 5584, 5692, 5804, 5916, 6032, 6148, 6268, 6388, 6512, 6640, 6768, 6900, 7036, 7172, 7312,
    }, {
           4,   13,   19,   27,   35,   44,   54,   64,   75,   87,   99,  112,  126,  139,  154,  168,
         183,  199,  214,  230,  247,  263,  280,  297,  314,  331,  349,  366,  384,  402,  420,  438,
         456,  475,  493,  511,  530,  548,  567,  586,  604,  623,  642,  660,  679,  698,  716,  735,
         753,  772,  791,  809,  828,  846,  865,  884,  902,  920,  939,  957,  976,  994, 1012, 1030,
        1049, 1067, 1085, 1103, 1121, 1139, 1157, 1175, 1193, 1211, 1229, 1246, 1264, 1282, 1299, 1317,
        1335, 1352, 1370, 1387, 1405, 1422, 1440, 1457, 1474, 1491, 1509, 1526, 1543, 1560, 1577, 1595,
        1627, 1660, 1693, 1725, 1758, 1791, 1824, 1856, 1889, 1922, 1954, 1987, 2020, 2052, 2085, 2118,
        2150, 2183, 2216, 2248, 2281, 2313, 2346, 2378, 2411, 2459, 2508, 2556, 2605, 2653, 2701, 2750,
        2798, 2847, 2895, 2943, 2992, 3040, 3088, 3137, 3185, 3234, 3298, 3362, 3426, 3491, 3555, 3619,
        3684, 3748, 3812, 3876, 3941, 4005, 4069, 4149, 4230, 4310, 4390, 4470, 4550, 4631, 4711, 4791,
        4871, 4967, 5064, 5160, 5256, 5352, 5448, 5544, 5641, 5737, 5849, 5961, 6073, 6185, 6297, 6410,
        6522, 6650, 6778, 6906, 7034, 7162, 7290, 7435, 7579, 7723, 7867, 8011, 8155, 8315, 8475, 8635,
        8795, 8956, 9132, 9308, 9484, 9660, 9836,10028,10220,10412,10604,10812,11020,11228,11437,11661,
       11885,12109,12333,12573,12813,13053,13309,13565,13821,14093,14365,14637,14925,15213,15502,15806,
       16110,16414,16734,17054,17390,17726,18062,18414,18766,19134,19502,19886,20270,20670,21070,21486,
       21902,22334,22766,23214,23662,24126,24590,25070,25551,26047,26559,27071,27599,28143,28687,29247,
    }
};

// Exact port of CodechalDecodeVp9::CtxBufDiffInit
static void vp9_ctx_buf_diff_init(uint8_t *ctxBuffer, bool setToKey) {
    uint32_t byteCnt = CODEC_VP9_INTER_PROB_OFFSET;
    // Clear the inter/key diff region first so key-frame skipped entries are zeroed!
    memset(ctxBuffer + CODEC_VP9_INTER_PROB_OFFSET, 0, CODECHAL_VP9_INTER_PROB_SIZE);

    for (uint32_t i = 0; i < VP9_INTER_MODE_CONTEXTS; i++)
        for (uint32_t j = 0; j < VP9_INTER_MODES - 1; j++)
            if (!setToKey) ctxBuffer[byteCnt++] = DefaultInterModeProbs[i][j]; else byteCnt++;

    for (uint32_t i = 0; i < VP9_SWITCHABLE_FILTERS + 1; i++)
        for (uint32_t j = 0; j < VP9_SWITCHABLE_FILTERS - 1; j++)
            if (!setToKey) ctxBuffer[byteCnt++] = DefaultSwitchableInterpProb[i][j]; else byteCnt++;

    for (uint32_t i = 0; i < VP9_INTRA_INTER_CTX; i++)
        if (!setToKey) ctxBuffer[byteCnt++] = DefaultIntraInterProb[i]; else byteCnt++;

    for (uint32_t i = 0; i < VP9_COMP_INTER_CTX; i++)
        if (!setToKey) ctxBuffer[byteCnt++] = DefaultCompInterProb[i]; else byteCnt++;

    for (uint32_t i = 0; i < VP9_REF_CONTEXTS; i++)
        for (uint32_t j = 0; j < 2; j++)
            if (!setToKey) ctxBuffer[byteCnt++] = DefaultSingleRefProb[i][j]; else byteCnt++;

    for (uint32_t i = 0; i < VP9_REF_CONTEXTS; i++)
        if (!setToKey) ctxBuffer[byteCnt++] = DefaultCompRefProb[i]; else byteCnt++;

    for (uint32_t i = 0; i < VP9_BLOCK_SIZE_GROUPS; i++)
        for (uint32_t j = 0; j < VP9_INTRA_MODES - 1; j++)
            if (!setToKey) ctxBuffer[byteCnt++] = DefaultIFYProb[i][j]; else byteCnt++;

    for (uint32_t i = 0; i < VP9_PARTITION_CONTEXTS; i++)
        for (uint32_t j = 0; j < VP9_PARTITION_TYPES - 1; j++)
            ctxBuffer[byteCnt++] = setToKey ? DefaultKFPartitionProb[i][j] : DefaultPartitionProb[i][j];

    for (uint32_t i = 0; i < VP9_MV_JOINTS - 1; i++)
        if (!setToKey) ctxBuffer[byteCnt++] = DefaultNmvContext.joints[i]; else byteCnt++;

    for (uint32_t i = 0; i < 2; i++) {
        if (!setToKey) {
            ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].sign;
            for (uint32_t j = 0; j < VP9_MV_CLASSES - 1; j++) ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].classes[j];
            for (uint32_t j = 0; j < VP9_CLASS0_SIZE - 1; j++) ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].class0[j];
            for (uint32_t j = 0; j < VP9_MV_OFFSET_BITS; j++) ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].bits[j];
        } else {
            byteCnt += 1 + (VP9_MV_CLASSES - 1) + (VP9_CLASS0_SIZE - 1) + VP9_MV_OFFSET_BITS;
        }
    }
    for (uint32_t i = 0; i < 2; i++) {
        if (!setToKey) {
            for (uint32_t j = 0; j < VP9_CLASS0_SIZE; j++)
                for (uint32_t k = 0; k < VP9_MV_FP_SIZE - 1; k++)
                    ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].class0_fp[j][k];
            for (uint32_t j = 0; j < VP9_MV_FP_SIZE - 1; j++)
                ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].fp[j];
        } else {
            byteCnt += VP9_CLASS0_SIZE * (VP9_MV_FP_SIZE - 1) + (VP9_MV_FP_SIZE - 1);
        }
    }
    for (uint32_t i = 0; i < 2; i++) {
        if (!setToKey) {
            ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].class0_hp;
            ctxBuffer[byteCnt++] = DefaultNmvContext.comps[i].hp;
        } else {
            byteCnt += 2;
        }
    }

    // 47 bytes of zeros
    byteCnt += 47;

    for (uint32_t i = 0; i < VP9_INTRA_MODES; i++)
        for (uint32_t j = 0; j < VP9_INTRA_MODES - 1; j++)
            ctxBuffer[byteCnt++] = setToKey ? DefaultKFUVModeProb[i][j] : DefaultIFUVProbs[i][j];
}

// Exact port of CodechalDecodeVp9::ContextBufferInit
static void vp9_context_buffer_init(uint8_t *ctxBuffer, bool setToKey) {
    memset(ctxBuffer, 0, CODEC_VP9_SEG_PROB_OFFSET);
    uint32_t byteCnt = 0;

    for (uint32_t i = 0; i < CODEC_VP9_TX_SIZE_CONTEXTS; i++)
        for (uint32_t j = 0; j < VP9_TX_SIZES - 3; j++)
            ctxBuffer[byteCnt++] = DefaultTxProbs.p8x8[i][j];
    for (uint32_t i = 0; i < CODEC_VP9_TX_SIZE_CONTEXTS; i++)
        for (uint32_t j = 0; j < VP9_TX_SIZES - 2; j++)
            ctxBuffer[byteCnt++] = DefaultTxProbs.p16x16[i][j];
    for (uint32_t i = 0; i < CODEC_VP9_TX_SIZE_CONTEXTS; i++)
        for (uint32_t j = 0; j < VP9_TX_SIZES - 1; j++)
            ctxBuffer[byteCnt++] = DefaultTxProbs.p32x32[i][j];

    byteCnt += 52;

    auto copy_coefs = [&](const CODEC_VP9_COEFF_PROBS_MODEL tbl[2]) {
        for (uint32_t bt = 0; bt < VP9_BLOCK_TYPES; bt++) {
            for (uint32_t rt = 0; rt < VP9_REF_TYPES; rt++) {
                for (uint32_t cb = 0; cb < VP9_COEF_BANDS; cb++) {
                    uint32_t nctx = (cb == 0) ? 3u : VP9_PREV_COEF_CONTEXTS;
                    for (uint32_t pc = 0; pc < nctx; pc++) {
                        for (uint32_t un = 0; un < VP9_UNCONSTRAINED_NODES; un++) {
                            ctxBuffer[byteCnt++] = tbl[bt][rt][cb][pc][un];
                        }
                    }
                }
            }
        }
    };
    copy_coefs(DefaultCoefProbs4x4);
    copy_coefs(DefaultCoefPprobs8x8);
    copy_coefs(DefaultCoefProbs16x16);
    copy_coefs(DefaultCoefProbs32x32);

    byteCnt += 16;

    for (uint32_t i = 0; i < VP9_MBSKIP_CONTEXTS; i++)
        ctxBuffer[byteCnt++] = DefaultMbskipProbs[i];

    vp9_ctx_buf_diff_init(ctxBuffer, setToKey);

    // Zero trailing 28 bytes after seg probs (offset 2020..2047)
    memset(ctxBuffer + CODEC_VP9_SEG_PROB_OFFSET + 10, 0, 28);
}

int v9_vp9_session_init(V9Vp9Session *s, V9VcsCtx *vcs, uint32_t max_w, uint32_t max_h, bool is_10bit) {
    if (!s || !vcs || max_w > 8192u || max_h > 8192u) return -1;
    memset(s, 0, sizeof(*s));
    s->vcs = vcs;
    s->max_width = std::max(max_w, 64u);
    s->max_height = std::max(max_h, 64u);
    s->is_10bit = is_10bit;

    s->sb_w = align_up(s->max_width, 64u) / 64u;
    s->sb_h = align_up(s->max_height, 64u) / 64u;
    uint64_t sbs = (uint64_t)s->sb_w * (uint64_t)s->sb_h;
    if (sbs == 0 || sbs > 65536ULL) return -1;
    s->seg_id_size = align_up((uint32_t)(sbs * 64ULL), 4096u);

    uint64_t off64 = 0;
    auto alloc_slice = [&](uint64_t sz) -> uint32_t {
        uint64_t cur = off64;
        uint64_t step = (std::max(sz, 4096ULL) + 4095ULL) & ~4095ULL;
        off64 += step;
        return (uint32_t)cur;
    };

    // Rowstore sizes matching Intel Gen12 HCP / Mesa ANV (conservative 10-bit/12-bit safe sizing)
    s->off_df_line        = alloc_slice((uint64_t)s->sb_w * 36ULL * 64ULL);
    s->off_df_tile_line   = alloc_slice((uint64_t)s->sb_w * 36ULL * 64ULL);
    s->off_df_tile_col    = alloc_slice((uint64_t)s->sb_h * 34ULL * 64ULL);
    s->off_meta_line      = alloc_slice((uint64_t)s->sb_w * 5ULL * 64ULL);
    s->off_meta_tile_line = alloc_slice((uint64_t)s->sb_w * 5ULL * 64ULL);
    s->off_meta_tile_col  = alloc_slice((uint64_t)s->sb_h * 5ULL * 64ULL);
    s->off_hvd_line       = alloc_slice((uint64_t)s->sb_w * 64ULL);
    s->off_hvd_tile       = alloc_slice((uint64_t)s->sb_w * 64ULL);
    for (int i = 0; i < 4; i++) s->off_prob[i] = alloc_slice(4096ULL);
    s->off_seg_id         = alloc_slice(s->seg_id_size);
    uint64_t mv_sz        = (sbs * 9ULL * 64ULL + 4095ULL) & ~4095ULL;
    s->off_mv[0]          = alloc_slice(mv_sz);
    s->off_mv[1]          = alloc_slice(mv_sz);
    if (off64 == 0 || off64 > UINT32_MAX) return -1;
    uint32_t off = (uint32_t)off64;

    if (v9_vcs_alloc(vcs, off, &s->scratch) != 0) return -1;
    memset(s->scratch.cpu, 0, off);

    for (int i = 0; i < 4; i++) {
        uint8_t *p = (uint8_t *)s->scratch.cpu + s->off_prob[i];
        memset(p + CODEC_VP9_SEG_PROB_OFFSET, CODEC_VP9_MAX_PROB, 10);
    }
    memset(s->seg_tree_probs, CODEC_VP9_MAX_PROB, 7);
    memset(s->seg_pred_probs, CODEC_VP9_MAX_PROB, 3);
    s->cur_mv_idx = 0;
    s->col_mv_idx = 1;
    return 0;
}

void v9_vp9_session_destroy(V9Vp9Session *s) {
    if (!s || !s->vcs) return;
    v9_vcs_free(s->vcs, &s->scratch);
    memset(s, 0, sizeof(*s));
}

namespace {
struct HcpCmdBuilder {
    std::vector<uint32_t> dw;
    std::vector<V9VcsPatch> patches;

    template <typename T>
    uint32_t emit(const T &cmd) {
        static_assert(sizeof(T) % 4 == 0, "cmd must be 4-byte multiple");
        uint32_t base = (uint32_t)dw.size();
        const uint32_t *p = reinterpret_cast<const uint32_t *>(&cmd);
        dw.insert(dw.end(), p, p + sizeof(T) / 4);
        return base;
    }

    uint32_t emit_dwords(const void *cmd, uint32_t count) {
        uint32_t base = (uint32_t)dw.size();
        const uint32_t *p = reinterpret_cast<const uint32_t *>(cmd);
        dw.insert(dw.end(), p, p + count);
        return base;
    }

    void add_patch(uint32_t cmd_base_dw, size_t field_byte_off, uint32_t res_id, uint32_t byte_off, bool is_write) {
        V9VcsPatch pt;
        pt.cmd_dw_off = cmd_base_dw + (uint32_t)(field_byte_off / 4);
        pt.res_id = res_id;
        pt.byte_off = byte_off;
        pt.is_write = is_write ? 1 : 0;
        patches.push_back(pt);
    }
};
} // namespace

int v9_vp9_decode_video(V9Vp9Session *s,
                        const VkVideoDecodeInfoKHR *frame_info,
                        V9Buffer *src_buf,
                        V9Image *dst_img,
                        V9Image *dpb_img,
                        V9Image *(*resolve_iv)(VkImageView)) {
    const VkVideoDecodeVP9PictureInfoKHR *vp9_pic = nullptr;
    for (const VkBaseInStructure *p = (const VkBaseInStructure *)frame_info->pNext; p; p = p->pNext) {
        if (p->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_VP9_PICTURE_INFO_KHR) {
            vp9_pic = (const VkVideoDecodeVP9PictureInfoKHR *)p;
            break;
        }
    }
    if (!vp9_pic || !vp9_pic->pStdPictureInfo) return -10;
    const StdVideoDecodeVP9PictureInfo *pic = vp9_pic->pStdPictureInfo;
    const StdVideoVP9ColorConfig *cc = pic->pColorConfig;
    const StdVideoVP9LoopFilter *lf = pic->pLoopFilter;
    const StdVideoVP9Segmentation *seg = pic->pSegmentation;

    V9Image *out_img = dpb_img ? dpb_img : dst_img;
    if (!out_img || !src_buf) return -11;

    uint32_t cur_w = frame_info->dstPictureResource.codedExtent.width;
    uint32_t cur_h = frame_info->dstPictureResource.codedExtent.height;
    if (cur_w == 0) cur_w = out_img->width;
    if (cur_h == 0) cur_h = out_img->height;

    if (frame_info->srcBufferOffset > src_buf->buf.size ||
        frame_info->srcBufferRange > src_buf->buf.size - frame_info->srcBufferOffset ||
        vp9_pic->compressedHeaderOffset > frame_info->srcBufferRange ||
        vp9_pic->compressedHeaderOffset < vp9_pic->uncompressedHeaderOffset ||
        vp9_pic->tilesOffset < vp9_pic->compressedHeaderOffset ||
        vp9_pic->tilesOffset > frame_info->srcBufferRange) {
        return -12;
    }

    // Grow scratch arena atomically: preserve old session & scratch intact if reallocation fails!
    if (cur_w > s->max_width || cur_h > s->max_height) {
        uint32_t new_w = std::max(cur_w, s->max_width);
        uint32_t new_h = std::max(cur_h, s->max_height);
        V9VcsCtx *vcs = s->vcs;
        bool is10 = s->is_10bit || out_img->is_10bit;
        V9Vp9Session next;
        if (v9_vp9_session_init(&next, vcs, new_w, new_h, is10) != 0) return -13;
        for (int i = 0; i < 4; i++) {
            memcpy((uint8_t *)next.scratch.cpu + next.off_prob[i],
                   (const uint8_t *)s->scratch.cpu + s->off_prob[i], 4096);
            next.pending_reset_full[i] = s->pending_reset_full[i];
            next.pending_copy_seg[i] = s->pending_copy_seg[i];
        }
        next.pending_reset_partial = s->pending_reset_partial;
        next.save_inter_probs = s->save_inter_probs;
        memcpy(next.inter_prob_saved, s->inter_prob_saved, sizeof(next.inter_prob_saved));
        memcpy(next.seg_tree_probs, s->seg_tree_probs, sizeof(next.seg_tree_probs));
        memcpy(next.seg_pred_probs, s->seg_pred_probs, sizeof(next.seg_pred_probs));
        memcpy(next.prev_refs, s->prev_refs, sizeof(next.prev_refs));
        next.has_prev_frame = s->has_prev_frame;
        next.prev_key_frame = s->prev_key_frame;
        next.prev_intra_only = s->prev_intra_only;
        next.prev_w = s->prev_w;
        next.prev_h = s->prev_h;
        next.cur_mv_idx = s->cur_mv_idx;
        next.col_mv_idx = s->col_mv_idx;
        v9_vcs_free(vcs, &s->scratch);
        *s = next;
    }

    bool key_frame = (pic->frame_type == STD_VIDEO_VP9_FRAME_TYPE_KEY);
    bool intra_only = pic->flags.intra_only != 0;
    bool is_inter = (!key_frame && !intra_only);
    bool error_resilient = pic->flags.error_resilient_mode != 0;
    bool is_scaling = (!s->has_prev_frame) || (cur_w != s->prev_w) || (cur_h != s->prev_h);

    // Resolve Last (0), Golden (1), AltRef (2) reference slots
    V9Image *ref_imgs[3] = { out_img, out_img, out_img };
    uint32_t ref_w[3] = { cur_w, cur_w, cur_w };
    uint32_t ref_h[3] = { cur_h, cur_h, cur_h };
    bool any_ref_scaled = false;

    if (is_inter) {
        for (int r = 0; r < 3; r++) {
            int32_t slot = vp9_pic->referenceNameSlotIndices[r];
            V9Image *found = nullptr;
            uint32_t rw = cur_w, rh = cur_h;
            for (uint32_t i = 0; i < frame_info->referenceSlotCount; i++) {
                if (frame_info->pReferenceSlots[i].slotIndex == slot &&
                    frame_info->pReferenceSlots[i].pPictureResource) {
                    found = resolve_iv(frame_info->pReferenceSlots[i].pPictureResource->imageViewBinding);
                    rw = frame_info->pReferenceSlots[i].pPictureResource->codedExtent.width;
                    rh = frame_info->pReferenceSlots[i].pPictureResource->codedExtent.height;
                    break;
                }
            }
            if (!found && slot >= 0 && slot < 16 && s->prev_refs[slot].img) {
                found = s->prev_refs[slot].img;
                rw = s->prev_refs[slot].coded_width;
                rh = s->prev_refs[slot].coded_height;
            }
            if (found) {
                ref_imgs[r] = found;
                ref_w[r] = rw ? rw : found->width;
                ref_h[r] = rh ? rh : found->height;
                if (ref_w[r] != cur_w || ref_h[r] != cur_h) any_ref_scaled = true;
            }
        }
    }

    // ---- 1. Probability buffer & segment ID state machine (exact Intel CodechalDecodeVp9 port) ----
    uint8_t cur_ctx_idx = pic->frame_context_idx & 3u;
    bool reset_all = key_frame || error_resilient || (pic->reset_frame_context == 3 && intra_only);
    bool reset_specified = (pic->reset_frame_context == 2 && intra_only);

    bool reset_seg_id = key_frame || is_scaling || error_resilient || intra_only;

    uint8_t frame_ctx_idx = cur_ctx_idx;
    if (key_frame || intra_only || error_resilient) {
        frame_ctx_idx = 0;
    }

    bool copy_seg_probs = false;
    bool reset_full_tbl = false;
    bool reset_partial_tbl = false;
    bool restore_inter_probs = false;
    bool save_inter_probs_tmp = false;

    if (pic->flags.segmentation_enabled && seg && seg->flags.segmentation_update_map) {
        copy_seg_probs = true;
        for (int c = 0; c < 4; c++) s->pending_copy_seg[c] = true;
        s->pending_copy_seg[frame_ctx_idx] = false;
        memcpy(s->seg_tree_probs, seg->segmentation_tree_probs, 7);
        if (seg->flags.segmentation_temporal_update) {
            memcpy(s->seg_pred_probs, seg->segmentation_pred_prob, 3);
        } else {
            memset(s->seg_pred_probs, CODEC_VP9_MAX_PROB, 3);
        }
    } else if (pic->flags.segmentation_enabled && s->pending_copy_seg[frame_ctx_idx]) {
        copy_seg_probs = true;
        s->pending_copy_seg[frame_ctx_idx] = false;
    }

    if (reset_all) {
        reset_full_tbl = true;
        s->pending_reset_partial = (key_frame || intra_only);
        for (int c = 1; c < 4; c++) s->pending_reset_full[c] = true;
        s->save_inter_probs = false;
    } else if (reset_specified) {
        if (cur_ctx_idx == 0) {
            reset_full_tbl = true;
            s->pending_reset_partial = true;
            s->save_inter_probs = false;
        } else {
            s->pending_reset_full[cur_ctx_idx] = true;
            if (!s->pending_reset_partial) {
                if (!s->save_inter_probs) {
                    save_inter_probs_tmp = true;
                    s->save_inter_probs = true;
                }
                reset_partial_tbl = true;
            }
        }
    } else if (intra_only) {
        if (!s->pending_reset_partial) {
            if (!s->save_inter_probs) {
                save_inter_probs_tmp = true;
                s->save_inter_probs = true;
            }
            reset_partial_tbl = true;
        }
    } else if (s->pending_reset_full[cur_ctx_idx]) {
        reset_full_tbl = true;
        s->pending_reset_full[cur_ctx_idx] = false;
    } else if (cur_ctx_idx == 0 && s->pending_reset_partial) {
        reset_partial_tbl = true;
        s->pending_reset_partial = false;
    } else if (cur_ctx_idx == 0 && s->save_inter_probs) {
        restore_inter_probs = true;
        s->save_inter_probs = false;
    }

    // Apply CPU updates directly to coherent GPU shared buffers before submission
    if (reset_seg_id) {
        memset((uint8_t *)s->scratch.cpu + s->off_seg_id, 0, s->seg_id_size);
    }

    uint8_t *prob_ptr = (uint8_t *)s->scratch.cpu + s->off_prob[frame_ctx_idx];
    bool set_to_key = (key_frame || intra_only);

    if (reset_full_tbl && copy_seg_probs) {
        vp9_context_buffer_init(prob_ptr, set_to_key);
        memcpy(prob_ptr + CODEC_VP9_SEG_PROB_OFFSET, s->seg_tree_probs, 7);
        memcpy(prob_ptr + CODEC_VP9_SEG_PROB_OFFSET + 7, s->seg_pred_probs, 3);
    } else {
        if (copy_seg_probs) {
            memcpy(prob_ptr + CODEC_VP9_SEG_PROB_OFFSET, s->seg_tree_probs, 7);
            memcpy(prob_ptr + CODEC_VP9_SEG_PROB_OFFSET + 7, s->seg_pred_probs, 3);
        }
        if (save_inter_probs_tmp) {
            memcpy(s->inter_prob_saved, prob_ptr + CODEC_VP9_INTER_PROB_OFFSET, CODECHAL_VP9_INTER_PROB_SIZE);
        }
        if (reset_full_tbl) {
            vp9_context_buffer_init(prob_ptr, set_to_key);
        } else if (reset_partial_tbl) {
            vp9_ctx_buf_diff_init(prob_ptr, set_to_key);
        }
        if (restore_inter_probs) {
            memcpy(prob_ptr + CODEC_VP9_INTER_PROB_OFFSET, s->inter_prob_saved, CODECHAL_VP9_INTER_PROB_SIZE);
        }
    }

    // ---- 2. Build Gen12 HCP VP9 command buffer ----
    HcpCmdBuilder cb;
    const uint32_t mocs_val = ((uint32_t)(getenv("V9_MOCS") ? atoi(getenv("V9_MOCS")) : 2) & 0x3fu) << 1;
    const bool use_vdctrl = (getenv("V9_VP9_NO_VDCTRL") == nullptr);
    const uint32_t bit_depth = cc ? cc->BitDepth : (s->is_10bit ? 10u : 8u);
    const uint32_t bpp_idx = (bit_depth > 10) ? 2u : (bit_depth > 8 ? 1u : 0u);
    const uint32_t out_surf_fmt = out_img->is_10bit
        ? mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD::SURFACE_FORMAT_P010
        : mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD::SURFACE_FORMAT_PLANAR4208;

    // 1. MI_FORCE_WAKEUP x2 (HEVC/HCP power well ON) + MI_FLUSH_DW
    for (int w = 0; w < 2; w++) {
        mhw_mi_g12_X::MI_FORCE_WAKEUP_CMD wake;
        wake.DW1.HevcPowerWellControl = 1;
        wake.DW1.MaskBits = 768;
        cb.emit(wake);
    }
    {
        mhw_mi_g12_X::MI_FLUSH_DW_CMD fl;
        fl.DW0.VideoPipelineCacheInvalidate = 1;
        cb.emit(fl);
    }

    // 2. VD_CONTROL_STATE (HCP Pipe Initialization)
    if (use_vdctrl) {
        mhw_mi_g12_X::VD_CONTROL_STATE_CMD vd;
        vd.DW0.MediaInstructionCommand = 0x0A; // VD_CONTROL_STATE for HCP
        vd.DW0.MediaInstructionOpcode = 0x07;  // HCP = 7
        vd.DW1.PipelineInitialization = 1;
        cb.emit(vd);
    }

    // 3. MFX_WAIT + HCP_PIPE_MODE_SELECT + MFX_WAIT
    {
        mhw_mi_g12_X::MFX_WAIT_CMD mw;
        mw.DW0.MfxSyncControlFlag = 1;
        cb.emit(mw);

        mhw_vdbox_hcp_g12_X::HCP_PIPE_MODE_SELECT_CMD sel;
        sel.DW1.CodecSelect = sel.CODEC_SELECT_DECODE;
        sel.DW1.CodecStandardSelect = sel.CODEC_STANDARD_SELECT_VP9;
        sel.DW1.Vp9DynamicScalingEnable = any_ref_scaled ? 1u : 0u;
        if (getenv("V9_VP9_PREFETCH_DISABLE")) sel.DW1.PrefetchDisable = 1u;
        sel.DW2.MediaSoftResetCounterPer1000Clocks = sel.MEDIA_SOFT_RESET_COUNTER_PER_1000_CLOCKS_DISABLE;
        cb.emit(sel);

        cb.emit(mw);
    }

    // 4. HCP_SURFACE_STATE (Current Decoded Picture = SurfaceId 0)
    {
        mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD ss;
        ss.DW1.SurfaceId = ss.SURFACE_ID_HEVCFORCURRENTDECODEDPICTURE; // 0
        ss.DW1.SurfacePitchMinus1 = out_img->pitch - 1;
        ss.DW2.SurfaceFormat = out_surf_fmt;
        ss.DW2.YOffsetForUCbInPixel = out_img->uv_y_off;
        ss.DW3.DefaultAlphaValue = 0xffffu;
        cb.emit(ss);
    }

    // 4b. HCP_SURFACE_STATE for Reference Pictures (Inter frames only: Last=2, Golden=3, AltRef=4)
    if (is_inter) {
        static const uint32_t ref_surf_ids[3] = {
            mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD::SURFACE_ID_PREVREFERENCEPICTURE,   // 2
            mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD::SURFACE_ID_GOLDENREFERENCEPICTURE, // 3
            mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD::SURFACE_ID_ALTREFREFERENCEPICTURE, // 4
        };
        for (int r = 0; r < 3; r++) {
            mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD ss;
            ss.DW1.SurfaceId = ref_surf_ids[r];
            ss.DW1.SurfacePitchMinus1 = ref_imgs[r]->pitch - 1;
            ss.DW2.SurfaceFormat = ref_imgs[r]->is_10bit
                ? ss.SURFACE_FORMAT_P010
                : ss.SURFACE_FORMAT_PLANAR4208;
            ss.DW2.YOffsetForUCbInPixel = ref_imgs[r]->uv_y_off;
            ss.DW3.DefaultAlphaValue = 0xffffu;
            cb.emit(ss);
        }
    }

    // 5. HCP_PIPE_BUF_ADDR_STATE
    {
        using BufCmd = mhw_vdbox_hcp_g12_X::HCP_PIPE_BUF_ADDR_STATE_CMD;
        BufCmd b;
        b.DecodedPictureMemoryAddressAttributes.DW0.Value = mocs_val;
        b.DeblockingFilterLineBufferMemoryAddressAttributes.DW0.Value = mocs_val;
        b.DeblockingFilterTileLineBufferMemoryAddressAttributes.DW0.Value = mocs_val;
        b.DeblockingFilterTileColumnBufferMemoryAddressAttributes.DW0.Value = mocs_val;
        b.MetadataLineBufferMemoryAddressAttributes.DW0.Value = mocs_val;
        b.MetadataTileLineBufferMemoryAddressAttributes.DW0.Value = mocs_val;
        b.MetadataTileColumnBufferMemoryAddressAttributes.DW0.Value = mocs_val;
        b.CurrentMotionVectorTemporalBufferMemoryAddressAttributes.DW0.Value = mocs_val;
        b.ReferencePictureBaseAddressMemoryAddressAttributes.DW0.Value = mocs_val;
        b.CollocatedMotionVectorTemporalBuffer07MemoryAddressAttributes.DW0.Value = mocs_val;
        b.Vp9ProbabilityBufferReadWriteMemoryAddressAttributes.DW0.Value = mocs_val;
        b.Vp9SegmentIdBufferReadWriteMemoryAddressAttributes.DW0.Value = mocs_val;
        b.Vp9HvdLineRowstoreBufferReadWriteMemoryAddressAttributes.DW0.Value = mocs_val;
        b.Vp9HvdTileRowstoreBufferReadWriteMemoryAddressAttributes.DW0.Value = mocs_val;

        uint32_t base = cb.emit(b);

        cb.add_patch(base, offsetof(BufCmd, DecodedPicture), out_img->buf.res_id, 0, true);
        cb.add_patch(base, offsetof(BufCmd, DeblockingFilterLineBuffer), s->scratch.res_id, s->off_df_line, true);
        cb.add_patch(base, offsetof(BufCmd, DeblockingFilterTileLineBuffer), s->scratch.res_id, s->off_df_tile_line, true);
        cb.add_patch(base, offsetof(BufCmd, DeblockingFilterTileColumnBuffer), s->scratch.res_id, s->off_df_tile_col, true);
        cb.add_patch(base, offsetof(BufCmd, MetadataLineBuffer), s->scratch.res_id, s->off_meta_line, true);
        cb.add_patch(base, offsetof(BufCmd, MetadataTileLineBuffer), s->scratch.res_id, s->off_meta_tile_line, true);
        cb.add_patch(base, offsetof(BufCmd, MetadataTileColumnBuffer), s->scratch.res_id, s->off_meta_tile_col, true);

        // Set all 8 ref slots to valid addresses (0=Last, 1=Golden, 2=AltRef, 3..7=dummy/out_img)
        for (int r = 0; r < 8; r++) {
            V9Image *ri = (r < 3) ? ref_imgs[r] : out_img;
            cb.add_patch(base, offsetof(BufCmd, ReferencePictureBaseAddressRefaddr07[r]), ri->buf.res_id, 0, false);
        }

        if (is_inter) {
            cb.add_patch(base, offsetof(BufCmd, CurrentMotionVectorTemporalBuffer),
                         s->scratch.res_id, s->off_mv[s->cur_mv_idx], true);
            cb.add_patch(base, offsetof(BufCmd, CollocatedMotionVectorTemporalBuffer07[0]),
                         s->scratch.res_id, s->off_mv[s->col_mv_idx], false);
        }

        cb.add_patch(base, offsetof(BufCmd, Vp9ProbabilityBufferReadWrite),
                     s->scratch.res_id, s->off_prob[frame_ctx_idx], true);
        cb.add_patch(base, offsetof(BufCmd, DW86_87),
                     s->scratch.res_id, s->off_seg_id, true);
        cb.add_patch(base, offsetof(BufCmd, Vp9HvdLineRowstoreBufferReadWrite),
                     s->scratch.res_id, s->off_hvd_line, true);
        cb.add_patch(base, offsetof(BufCmd, Vp9HvdTileRowstoreBufferReadWrite),
                     s->scratch.res_id, s->off_hvd_tile, true);
    }

    // 6. HCP_IND_OBJ_BASE_ADDR_STATE
    {
        using IndCmd = mhw_vdbox_hcp_g12_X::HCP_IND_OBJ_BASE_ADDR_STATE_CMD;
        IndCmd ind;
        ind.HcpIndirectBitstreamObjectMemoryAddressAttributes.DW0.Value = mocs_val;
        uint32_t base = cb.emit(ind);
        uint32_t aligned_off = (uint32_t)(frame_info->srcBufferOffset & ~4095ULL);
        cb.add_patch(base, offsetof(IndCmd, HcpIndirectBitstreamObjectBaseAddress),
                     src_buf->buf.res_id, aligned_off, false);
    }

    // 7. HCP_VP9_SEGMENT_STATE (1 segment if !segmentation_enabled, else 8 segments)
    uint32_t num_segs = pic->flags.segmentation_enabled ? 8u : 1u;
    for (uint32_t seg_id = 0; seg_id < num_segs; seg_id++) {
        mhw_vdbox_hcp_g12_X::HCP_VP9_SEGMENT_STATE_CMD sc;
        sc.DW1.SegmentId = seg_id;

        uint8_t feat_en = (pic->flags.segmentation_enabled && seg) ? seg->FeatureEnabled[seg_id] : 0;
        bool abs_mode = (seg && seg->flags.segmentation_abs_or_delta_update);

        // Reference & Skip features
        if (feat_en & (1u << 2)) { // SEG_LVL_REF_FRAME
            sc.DW2.SegmentReferenceEnabled = 1;
            int ref_val = seg->FeatureData[seg_id][2];
            if (key_frame || intra_only) ref_val = 0;
            sc.DW2.SegmentReference = (uint32_t)(ref_val & 3);
        }
        if (feat_en & (1u << 3)) { // SEG_LVL_SKIP
            sc.DW2.SegmentSkipped = 1;
        }

        // Quantizer calculation
        int q = (int)pic->base_q_idx;
        if (feat_en & (1u << 0)) { // SEG_LVL_ALT_Q
            q = abs_mode ? (int)seg->FeatureData[seg_id][0] : (q + (int)seg->FeatureData[seg_id][0]);
        }
        q = std::clamp(q, 0, 255);
        int qydc  = std::clamp(q + (int)pic->delta_q_y_dc,  0, 255);
        int qyac  = q;
        int quvdc = std::clamp(q + (int)pic->delta_q_uv_dc, 0, 255);
        int quvac = std::clamp(q + (int)pic->delta_q_uv_ac, 0, 255);

        sc.DW5.LumaDcQuantScaleDecodeModeOnly   = (uint16_t)kVp9DcQlookup[bpp_idx][qydc];
        sc.DW5.LumaAcQuantScaleDecodeModeOnly   = (uint16_t)kVp9AcQlookup[bpp_idx][qyac];
        sc.DW6.ChromaDcQuantScaleDecodeModeOnly = (uint16_t)kVp9DcQlookup[bpp_idx][quvdc];
        sc.DW6.ChromaAcQuantScaleDecodeModeOnly = (uint16_t)kVp9AcQlookup[bpp_idx][quvac];

        // Loop filter level [ref 0..3][mode 0..1] (VP9 spec 8.8.1: level 0 disables filtering regardless of deltas)
        int base_lf = lf ? (int)lf->loop_filter_level : 0;
        if (feat_en & (1u << 1)) { // SEG_LVL_ALT_L
            base_lf = abs_mode ? (int)seg->FeatureData[seg_id][1] : (base_lf + (int)seg->FeatureData[seg_id][1]);
        }
        base_lf = std::clamp(base_lf, 0, 63);

        uint8_t fl[4][2];
        if (!lf || lf->loop_filter_level == 0 || base_lf == 0) {
            memset(fl, 0, sizeof(fl));
        } else if (!lf->flags.loop_filter_delta_enabled) {
            for (int r = 0; r < 4; r++) fl[r][0] = fl[r][1] = (uint8_t)base_lf;
        } else {
            int scale = 1 << (base_lf >> 5);
            fl[0][0] = (uint8_t)std::clamp(base_lf + (int)lf->loop_filter_ref_deltas[0] * scale, 0, 63);
            fl[0][1] = fl[0][0];
            for (int r = 1; r < 4; r++) {
                for (int m = 0; m < 2; m++) {
                    int v = base_lf + ((int)lf->loop_filter_ref_deltas[r] + (int)lf->loop_filter_mode_deltas[m]) * scale;
                    fl[r][m] = (uint8_t)std::clamp(v, 0, 63);
                }
            }
        }
        sc.DW3.Filterlevelref0Mode0 = fl[0][0];
        sc.DW3.Filterlevelref0Mode1 = fl[0][1];
        sc.DW3.Filterlevelref1Mode0 = fl[1][0];
        sc.DW3.Filterlevelref1Mode1 = fl[1][1];
        sc.DW4.Filterlevelref2Mode0 = fl[2][0];
        sc.DW4.Filterlevelref2Mode1 = fl[2][1];
        sc.DW4.Filterlevelref3Mode0 = fl[3][0];
        sc.DW4.Filterlevelref3Mode1 = fl[3][1];

        cb.emit(sc);
    }

    // 8. HCP_VP9_PIC_STATE (Gen12 Decode uses ONLY 12 dwords: DW0.DwordLength = 10 -> 0x73b0000a!)
    {
        mhw_vdbox_hcp_g12_X::HCP_VP9_PIC_STATE_CMD ps;
        ps.DW0.DwordLength = 12 - 2; // 10 -> 12 dwords total

        ps.DW1.FrameWidthInPixelsMinus1  = align_up(cur_w, 8u) - 1;
        ps.DW1.FrameHeightInPixelsMinus1 = align_up(cur_h, 8u) - 1;

        bool lossless = (pic->base_q_idx == 0 && pic->delta_q_y_dc == 0 &&
                         pic->delta_q_uv_dc == 0 && pic->delta_q_uv_ac == 0);

        ps.DW2.FrameType                 = key_frame ? 0u : 1u;
        ps.DW2.AdaptProbabilitiesFlag    = (!error_resilient && !pic->flags.frame_parallel_decoding_mode) ? 1u : 0u;
        ps.DW2.IntraonlyFlag             = intra_only ? 1u : 0u;
        ps.DW2.RefreshFrameContext       = pic->flags.refresh_frame_context ? 1u : 0u;
        ps.DW2.ErrorResilientMode        = error_resilient ? 1u : 0u;
        ps.DW2.FrameParallelDecodingMode = pic->flags.frame_parallel_decoding_mode ? 1u : 0u;
        ps.DW2.FilterLevel               = lf ? lf->loop_filter_level : 0u;
        ps.DW2.SharpnessLevel            = lf ? lf->loop_filter_sharpness : 0u;
        ps.DW2.SegmentationEnabled       = pic->flags.segmentation_enabled ? 1u : 0u;
        ps.DW2.SegmentationUpdateMap     = (pic->flags.segmentation_enabled && seg && seg->flags.segmentation_update_map) ? 1u : 0u;
        ps.DW2.LosslessMode              = lossless ? 1u : 0u;
        ps.DW2.SegmentIdStreamoutEnable  = ps.DW2.SegmentationUpdateMap;

        uint32_t seg_streamin = 0;
        if (intra_only || key_frame || error_resilient || is_scaling) {
            seg_streamin = 1;
        } else if (pic->flags.segmentation_enabled && seg) {
            if (!seg->flags.segmentation_update_map || seg->flags.segmentation_temporal_update) {
                seg_streamin = 1;
            }
        }
        ps.DW2.SegmentIdStreaminEnable = seg_streamin;

        ps.DW3.Log2TileColumn = pic->tile_cols_log2;
        ps.DW3.Log2TileRow    = pic->tile_rows_log2;
        // VP9 Profile 0 & 2 are always 4:2:0 (ChromaSamplingFormat = 0).
        // FFmpeg n8.0 vulkan_vp9.c leaves subsampling_x/y = 0 on inter frames (fixed in FFmpeg master),
        // which would wrongly program YUV 4:4:4 and hang HCP on every inter frame!
        uint32_t chroma_fmt = 0u;
        if (pic->profile != STD_VIDEO_VP9_PROFILE_0 && pic->profile != STD_VIDEO_VP9_PROFILE_2 && cc) {
            chroma_fmt = (cc->subsampling_x == 1 && cc->subsampling_y == 1) ? 0u : (cc->subsampling_x == 1 ? 1u : 2u);
        }
        ps.DW3.ChromaSamplingFormat = chroma_fmt;
        ps.DW3.Bitdepthminus8       = (bit_depth >= 8) ? (bit_depth - 8u) : 0u;
        ps.DW3.ProfileLevel         = (uint32_t)pic->profile;

        uint32_t uncomp_hdr_len = vp9_pic->compressedHeaderOffset - vp9_pic->uncompressedHeaderOffset;
        uint32_t first_part_sz  = vp9_pic->tilesOffset - vp9_pic->compressedHeaderOffset;
        ps.DW10.UncompressedHeaderLengthInBytes70 = uncomp_hdr_len & 0xffu;
        ps.DW10.FirstPartitionSizeInBytes150      = first_part_sz & 0xffffu;

        if (is_inter) {
            ps.DW2.AllowHiPrecisionMv = pic->flags.allow_high_precision_mv ? 1u : 0u;
            ps.DW2.McompFilterType    = (uint32_t)pic->interpolation_filter;
            ps.DW2.SegmentationTemporalUpdate =
                (ps.DW2.SegmentationUpdateMap && seg && seg->flags.segmentation_temporal_update) ? 1u : 0u;
            // FFmpeg vulkan_vp9.c shifts ref_frame_sign_bias[i] << i for i=1..3 (LAST=1, GOLDEN=2, ALTREF=3)
            ps.DW2.RefFrameSignBias02 = (pic->ref_frame_sign_bias_mask >> 1) & 0x7u;
            ps.DW2.LastFrameType      = (s->has_prev_frame && !s->prev_key_frame) ? 1u : 0u;
            // UsePrevFrameMvs is computed directly by FFmpeg from VP9 spec (immune to FFmpeg 8.0 show_frame typo)
            ps.DW2.UsePrevInFindMvReferences =
                (pic->flags.UsePrevFrameMvs && s->has_prev_frame && !is_scaling &&
                 !error_resilient && !s->prev_key_frame && !s->prev_intra_only) ? 1u : 0u;

            static constexpr uint32_t kScaleFactor = (1u << 14);
            ps.DW4.HorizontalScaleFactorForLast   = (ref_w[0] * kScaleFactor) / cur_w;
            ps.DW4.VerticalScaleFactorForLast     = (ref_h[0] * kScaleFactor) / cur_h;
            ps.DW5.HorizontalScaleFactorForGolden = (ref_w[1] * kScaleFactor) / cur_w;
            ps.DW5.VerticalScaleFactorForGolden   = (ref_h[1] * kScaleFactor) / cur_h;
            ps.DW6.HorizontalScaleFactorForAltref = (ref_w[2] * kScaleFactor) / cur_w;
            ps.DW6.VerticalScaleFactorForAltref   = (ref_h[2] * kScaleFactor) / cur_h;

            ps.DW7.LastFrameWidthInPixelsMinus1    = ref_w[0] - 1;
            ps.DW7.LastFrameHieghtInPixelsMinus1   = ref_h[0] - 1;
            ps.DW8.GoldenFrameWidthInPixelsMinus1  = ref_w[1] - 1;
            ps.DW8.GoldenFrameHieghtInPixelsMinus1 = ref_h[1] - 1;
            ps.DW9.AltrefFrameWidthInPixelsMinus1  = ref_w[2] - 1;
            ps.DW9.AltrefFrameHieghtInPixelsMinus1 = ref_h[2] - 1;
        }

        cb.emit_dwords(&ps, 12);
    }

    // 9. HCP_BSD_OBJECT
    {
        mhw_vdbox_hcp_g12_X::HCP_BSD_OBJECT_CMD bsd;
        uint32_t start_off = (uint32_t)(frame_info->srcBufferOffset & 4095ULL) + vp9_pic->compressedHeaderOffset;
        uint32_t bsd_len   = (uint32_t)(frame_info->srcBufferRange - vp9_pic->compressedHeaderOffset);
        bsd.DW1.IndirectBsdDataLength    = bsd_len;
        bsd.DW2.IndirectDataStartAddress = start_off;
        cb.emit(bsd);
    }

    // 10. VD_CONTROL_STATE (MemoryImplicitFlush) + VD_PIPELINE_FLUSH + MI_FLUSH_DW
    if (use_vdctrl) {
        mhw_mi_g12_X::VD_CONTROL_STATE_CMD vd;
        vd.DW0.MediaInstructionCommand = 0x0A;
        vd.DW0.MediaInstructionOpcode = 0x07;
        vd.DW2.MemoryImplicitFlush = 1;
        cb.emit(vd);
    }
    {
        mhw_vdbox_vdenc_g12_X::VD_PIPELINE_FLUSH_CMD pf;
        pf.DW1.HevcPipelineDone = 1;
        pf.DW1.VdCommandMessageParserDone = 1;
        pf.DW1.HevcPipelineCommandFlush = 1;
        cb.emit(pf);

        mhw_mi_g12_X::MI_FLUSH_DW_CMD fl;
        fl.DW0.VideoPipelineCacheInvalidate = 1;
        cb.emit(fl);
    }

    if (getenv("V9_VP9_DEBUG")) {
        fprintf(stderr, "[v9vp9] %ux%u %s ctx=%u reset=%u refr=%u par=%u er=%u seg=%u q=%u lf=%u/%u interp=%u sb=0x%x usePrev=%u tc=%u tr=%u uncomp=%u part1=%u off=%llu range=%llu out=%u refs=[%d:%u,%d:%u,%d:%u] np=%zu ndw=%zu\n",
                cur_w, cur_h, key_frame ? "KEY" : (intra_only ? "INTRA" : "INTER"),
                frame_ctx_idx, (unsigned)pic->reset_frame_context,
                (unsigned)pic->flags.refresh_frame_context,
                (unsigned)pic->flags.frame_parallel_decoding_mode,
                (unsigned)pic->flags.error_resilient_mode,
                (unsigned)pic->flags.segmentation_enabled,
                (unsigned)pic->base_q_idx,
                lf ? (unsigned)lf->loop_filter_level : 0u,
                lf ? (unsigned)lf->loop_filter_sharpness : 0u,
                (unsigned)pic->interpolation_filter,
                (unsigned)pic->ref_frame_sign_bias_mask,
                (unsigned)pic->flags.UsePrevFrameMvs,
                (unsigned)pic->tile_cols_log2,
                (unsigned)pic->tile_rows_log2,
                vp9_pic->compressedHeaderOffset - vp9_pic->uncompressedHeaderOffset,
                vp9_pic->tilesOffset - vp9_pic->compressedHeaderOffset,
                (unsigned long long)frame_info->srcBufferOffset,
                (unsigned long long)frame_info->srcBufferRange,
                out_img->buf.res_id,
                vp9_pic->referenceNameSlotIndices[0], ref_imgs[0]->buf.res_id,
                vp9_pic->referenceNameSlotIndices[1], ref_imgs[1]->buf.res_id,
                vp9_pic->referenceNameSlotIndices[2], ref_imgs[2]->buf.res_id,
                cb.patches.size(), cb.dw.size());
    }

    uint64_t t0 = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);
    int sr = v9_vcs_submit(s->vcs, cb.dw.data(), (uint32_t)cb.dw.size(),
                           cb.patches.data(), (uint32_t)cb.patches.size());
    double ms = (double)(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) - t0) / 1e6;
    if (getenv("V9_VP9_DEBUG")) {
        const uint8_t *yp = (const uint8_t *)out_img->buf.cpu;
        size_t nz = 0;
        for (size_t i = 0; i < (size_t)out_img->pitch * cur_h; i++) if (yp[i]) nz++;
        fprintf(stderr, "[v9vp9] submit sr=%d time=%.2f ms y_nonzero=%zu/%zu first8=%02x %02x %02x %02x %02x %02x %02x %02x prob0..7=%02x %02x %02x %02x %02x %02x %02x %02x prob1667..1674=%02x %02x %02x %02x %02x %02x %02x %02x\n",
                sr, ms, nz, (size_t)out_img->pitch * cur_h,
                yp[0], yp[1], yp[2], yp[3], yp[4], yp[5], yp[6], yp[7],
                prob_ptr[0], prob_ptr[1], prob_ptr[2], prob_ptr[3], prob_ptr[4], prob_ptr[5], prob_ptr[6], prob_ptr[7],
                prob_ptr[1667], prob_ptr[1668], prob_ptr[1669], prob_ptr[1670], prob_ptr[1671], prob_ptr[1672], prob_ptr[1673], prob_ptr[1674]);
    }
    if (sr != 0) return sr;

    // Update session tracking state after successful decode
    if (is_inter) {
        std::swap(s->cur_mv_idx, s->col_mv_idx);
    }
    s->has_prev_frame  = true;
    s->prev_key_frame  = key_frame;
    s->prev_intra_only = intra_only;
    s->prev_w          = cur_w;
    s->prev_h          = cur_h;

    if (frame_info->pSetupReferenceSlot) {
        int32_t slot = frame_info->pSetupReferenceSlot->slotIndex;
        if (slot >= 0 && slot < 16) {
            s->prev_refs[slot].img = out_img;
            s->prev_refs[slot].coded_width = cur_w;
            s->prev_refs[slot].coded_height = cur_h;
        }
    }

    return 0;
}
