const express = require("express");
const router = express.Router();
const { analyze } = require("../services/pythonBridge");
router.post("/", async (req, res) => {
  try {
    const text = req.body.text || "";
    const result = await analyze(text);
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: "analyze_failed" });
  }
});
module.exports = router;
