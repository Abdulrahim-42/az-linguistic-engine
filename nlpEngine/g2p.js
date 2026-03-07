function g2p(text) {
  const map = {
    "a":"a","b":"b","c":"dʒ","ç":"tʃ","d":"d","e":"e","ə":"æ","f":"f","g":"g",
    "ğ":"ɣ","h":"h","x":"x","ı":"ɯ","i":"i","j":"ʒ","k":"k","q":"q","l":"l",
    "m":"m","n":"n","o":"o","ö":"ø","p":"p","r":"r","s":"s","ş":"ʃ","t":"t",
    "u":"u","ü":"y","v":"v","y":"j","z":"z","w":"v"
  };
  const t = text.toLocaleLowerCase("az");
  let out = [];
  for (let ch of t) {
    if (map[ch]) out.push(map[ch]);
  }
  return out;
}

module.exports = { g2p };
