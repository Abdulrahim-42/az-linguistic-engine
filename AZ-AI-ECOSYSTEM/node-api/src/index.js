const express = require("express");
const app = express();
app.use(express.json());
const speechRoutes = require("./routes/speech");
const analyzeRoutes = require("./routes/analyze");

// Botu başlatırıq
require("./bot/bot");

app.use("/speech", speechRoutes);
app.use("/analyze", analyzeRoutes);
const port = parseInt(process.env.NODE_PORT || "3000", 10);
app.listen(port, () => {
    console.log(`Node API listening on port ${port}`);
});
