static void xeRetryWorker(thread_call_param_t, thread_call_param_t) {
	auto *cb = NGreen::callback;
	if (!cb || !gRetryPend) return;
	if (gRetryAcc) Gen11::xeForceWakePub(gRetryAcc, true, 0b101, 3);
	uint32_t st = 0, us = 0, resultado = 0;
	for (; us < 200000; us += 50) {
		st = cb->readReg32(0x2234);
		if (!(st & 0x40000000)) { resultado = 1; break; }  // o hardware aceitou sozinho
		if (cb->readReg32(0x2510) != gRetryQ[0] || cb->readReg32(0x2514) != gRetryQ[1]) { resultado = 2; break; }  // driver escreveu outra
		if ((st & 0xff) == 0x01 || !(st & 0x18)) {  // ocioso: repete a carga
			cb->writeReg32(0x2550, 1);
			IODelay(20);
			resultado = 3; st = cb->readReg32(0x2234);
			break;
		}
		IODelay(50);
	}
	if (gRetryAcc) Gen11::xeForceWakePub(gRetryAcc, false, 0b101, 3);
	xeEv('RTRY', resultado, st, us);
	gRetryPend = 0;
}
