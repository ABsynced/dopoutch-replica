// Limiteur du bus « EFFETS » du client (docs/sons.md) : plafond exact, attaque immediate, relache exponentielle, canaux lies.
// Charge par src/ui/audio.ts dans un AudioWorklet.
class ClientLimiter extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const { ceiling, release } = options.processorOptions;
    this.ceiling = 10 ** (ceiling / 20);
    this.back = 1 - Math.exp(-1 / (release * sampleRate));
    this.gain = 1;
  }

  process([input], [output]) {
    if (!input.length) return true;
    for (let i = 0; i < output[0].length; i++) {
      let peak = 0;
      for (const channel of input) peak = Math.max(peak, Math.abs(channel[i]));
      const target = peak > this.ceiling ? this.ceiling / peak : 1;
      this.gain = target < this.gain ? target : this.gain + (target - this.gain) * this.back;
      // La relache ne doit jamais laisser passer un echantillon au-dessus du plafond.
      const gain = Math.min(this.gain, target);
      for (let c = 0; c < output.length; c++) output[c][i] = (input[c] ?? input[0])[i] * gain;
    }
    return true;
  }
}
registerProcessor('client-limiter', ClientLimiter);
