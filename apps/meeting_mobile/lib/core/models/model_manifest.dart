class MobileModelFile {
  const MobileModelFile(this.id, this.name, this.bytes, this.sha256);
  final String id, name, sha256;
  final int bytes;
}

const phoneModelVersion = 'sensevoice-20240717-int8';
const phoneModelFiles = <MobileModelFile>[
  MobileModelFile(
    'sensevoice',
    'model.int8.onnx',
    239233841,
    'c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51',
  ),
  MobileModelFile(
    'tokens',
    'tokens.txt',
    315894,
    'f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc',
  ),
  MobileModelFile(
    'vad',
    'silero_vad.onnx',
    1807522,
    'a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28',
  ),
];
