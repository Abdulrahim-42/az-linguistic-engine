const express = require("express");
const router = express.Router();
const { generateVoice } = require("../services/audioService");
router.post("/tts", async (req, res) => {
  try {
    const text = req.body.text || "";
    const opts = req.body.options || {};
    const url = await generateVoice(text, opts);
    res.json({ audio: url });
  } catch (e) {
    res.status(500).json({ error: "tts_failed" });
  }
});
module.exports = router;
